//! routers/tiep_nhan.py — ba tuyến "ảnh" của trang Tiếp nhận mà phần việc chỉ đụng CSDL / kho tệp (quy tắc ở trung_tam/tiep_nhan.py,
//! scripts/may_chu/nan.py): Chỉnh 4 góc (`…/trang/{id}/nan`), Thu hồi (`…/thu-hoi`), Dọn ảnh cũ (`…/tiep-nhan/don-anh`). Dùng chung khung
//! `_ghi` (hồ sơ, quyền, Idempotency-Key, khóa hàng, `rev`) với `tiep_nhan.rs`.
//!
//! Nhường Python (đã rollback, Python làm lại từ đầu):
//! - Chỉnh 4 góc: góc bìa đổi mà máy chủ sẽ đọc lại mã từ bìa (RapidOCR nền); thân `goc` dạng pydantic tự đổi kiểu (chữ, true…) hay lỗi
//!   lồng; góc cũ trong CSDL có số thực Python ghi lại khác chữ.
//! - Thu hồi: hồ sơ đã có phần ở OCR phải gỡ (`go_ket_qua_ocr` — gộp manifest / tổng kết bằng 4_ocr_processor) hay ở hồ sơ quét của thôn
//!   (`ho_so_quet.ap_doi`): bản Rust chỉ làm khi việc OCR còn chờ (bỏ hồ sơ khỏi việc, hết thì hủy việc) hoặc chưa có gì để gỡ.
//! - Dọn ảnh: `chuyen` không phải dict, số thực lạ.
//!
//! Idempotency-Key: như `tiep_nhan.rs`, `lap_lai` giữ chỗ `khoa_lap` (INSERT) trước các chỗ nhường muộn — bìa đổi, phải gỡ OCR / hồ sơ quét,
//! JSON cũ dạng lạ: các kiểm đó cần hồ sơ đã khóa hàng (sau `vao_viec`) hay phần đã ghi, không dời lên trước được mà giữ đúng thứ tự lỗi.
//! Nhường thì rollback bỏ dòng giữ chỗ, Python làm lại từ đầu — chỉ tốn một số của bộ đếm id `khoa_lap`.
//!
//! Ảnh (gửi trang, đọc vùng, Chuyển — ghép PDF, ảnh trang đã nắn / xoay / thu nhỏ) ở lại Python: giải nén / ghi JPEG của bản Rust không
//! trùng từng byte libjpeg-turbo (rust/README.md mục *Ảnh và OCR*).

use std::collections::{BTreeSet, HashMap};
use std::path::{Path, PathBuf};

use hyper::StatusCode;
use loi::ma::khoa_ma_ho_so;
use loi::py::{lam_tron, repr};
use serde::Serialize;
use serde_json::json;
use serde_json::value::RawValue;
use sqlx::Row;

use super::than::Than;
use super::tiep_nhan::{
    DOI_TUONG, Hs, dau_rev, dia_ban_sua, doc_rev, hinh_bia, kiem_xoa, loi_409, loi_422, nhat_ky, nhuong_neu_doc_bia, phai_sua_duoc,
    sau_doi_bia, sua_va_phat, ten_thuong, trang_cua, trang_id, vao_viec,
};
use super::viec::phat_viec;
use super::{Ghi, Lap, NhatKy, TraLoi};
use crate::csdl::json;
use crate::json_py::{J, la_thuc, ngay_thuong, thuc};
use crate::loi_api::{Kq, Loi, khong_co};
use crate::tep::tiep_nhan::THU_MUC_LAM_RO;
use crate::tuyen::tiep_nhan::json_mot;

/// tiep_nhan.NGAY_GIU_ANH
const NGAY_GIU_ANH: i32 = 30;
/// Giờ Việt Nam lúc này như `datetime.now(GIO_VN).isoformat(timespec='seconds')`.
const SQL_LUC: &str = "SELECT to_char(clock_timestamp() AT TIME ZONE interval '7 hours', 'YYYY-MM-DD\"T\"HH24:MI:SS') || '+07:00'";

/// Kho tệp của máy chủ: chưa đặt (Python trả 503), đường dẫn tương đối → nhường.
fn kho(g: &Ghi<'_>) -> Kq<PathBuf> {
    match &g.app.cau_hinh.kho_tep {
        None => Err(Loi::Nhuong("chưa đặt kho tệp: bản Python trả 503")),
        Some(p) if p.is_relative() => Err(Loi::Nhuong("kho tệp là đường dẫn tương đối")),
        Some(p) => Ok(p.clone()),
    }
}

/// Cột JSON mà bản Python đọc vào dict / list rồi ghi lại (json.loads → json.dumps): mọi số thực phải ra lại đúng chữ JSONB đang giữ,
/// không thì chữ bản Rust ghi nguyên khác chữ Python ghi lại → nhường.
pub(crate) fn so_giu_nguyen(v: &J) -> bool {
    match v {
        J::So(s) if la_thuc(s) => thuc(s).is_ok_and(|x| repr(x) == *s),
        J::Ds(ds) => ds.iter().all(so_giu_nguyen),
        J::Dict(ds) => ds.iter().all(|(_, x)| so_giu_nguyen(x)),
        _ => true,
    }
}

fn doc_json(r: &sqlx::postgres::PgRow, cot: &str) -> Kq<J> {
    let v = J::cot(json(r, cot)?)?;
    if so_giu_nguyen(&v) {
        Ok(v)
    } else {
        Err(Loi::Nhuong("JSONB có số thực Python ghi lại khác chữ"))
    }
}

/// Cuối routers/tiep_nhan._ghi: hồ sơ mới (kèm kiểm lô) → lưu phản hồi cho Idempotency-Key. Bản ghi bản Python còn giữ trong bộ nhớ thì trả
/// lời theo thuộc tính vừa gán (thứ tự khóa của dict), không theo JSONB — `sua` đặt lại các ô đó trên khuôn `json_mot`.
async fn tra_ho_so(g: &mut Ghi<'_>, lap: &Lap, id: i64, sua: impl FnOnce(&mut Vec<(String, J)>) -> Kq<()>) -> Kq<TraLoi> {
    const HONG: Loi = Loi::Nhuong("không viết được JSON");
    let ho_so = json_mot(g.kn, &g.ai, id, true).await?;
    let mut ho_so = J::doc(ho_so.get())?;
    let J::Dict(ds) = &mut ho_so else { return Err(HONG) };
    sua(ds)?;
    let ho_so = RawValue::from_string(serde_json::to_string(&ho_so).map_err(|_| HONG)?).map_err(|_| HONG)?;
    g.tra_lap(lap, StatusCode::OK, &ho_so).await
}

pub(super) async fn luc_vn(g: &mut Ghi<'_>) -> Kq<String> {
    Ok(sqlx::query_scalar(SQL_LUC).fetch_one(&mut *g.kn).await?)
}

// ------------------------------------------------------------------------------------------------------------ Chỉnh 4 góc
type Goc = [[f64; 2]; 4];

const CAU_DU_GOC: &str = "Cần đủ 4 góc, mỗi góc hai số";
const CAU_THU_TU: &str = "Chấm 4 góc theo thứ tự trái trên, phải trên, phải dưới, trái dưới của tờ giấy";

/// max / min dựng sẵn của Python: giữ phần tử đầu khi không có phần tử sau lớn (nhỏ) hơn hẳn (-0.0 giữ nguyên).
fn max_py(a: f64, b: f64) -> f64 {
    if b > a { b } else { a }
}

fn min_py(a: f64, b: f64) -> f64 {
    if b < a { b } else { a }
}

/// nan.dien_tich (công thức dây giày; `sum` cộng lần lượt từ 0).
fn dien_tich(d: &Goc) -> f64 {
    let mut s = 0.0;
    for i in 0..4 {
        let (a, b) = (d[i], d[(i + 1) % 4]);
        s += a[0] * b[1] - b[0] * a[1];
    }
    s.abs() / 2.0
}

/// nan.kiem_goc: → góc đã kẹp 0–1 và làm tròn 4 chữ số; sai → câu của ValueError.
fn kiem_goc(goc: &[Vec<f64>]) -> Result<Goc, &'static str> {
    if goc.len() != 4 || goc.iter().any(|p| p.len() != 2 || !p.iter().all(|v| v.is_finite())) {
        return Err(CAU_DU_GOC);
    }
    if goc.iter().flatten().any(|&v| !(-0.01..=1.01).contains(&v)) {
        return Err("Góc nằm ngoài ảnh — chấm lại trong ảnh");
    }
    let mut d = [[0.0; 2]; 4];
    for (o, p) in d.iter_mut().zip(goc) {
        for (x, v) in o.iter_mut().zip(p) {
            *x = lam_tron(min_py(max_py(*v, 0.0), 1.0), 4);
        }
    }
    for i in 0..4 {
        let (a, b, c) = (d[i], d[(i + 1) % 4], d[(i + 2) % 4]);
        if (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]) <= 0.0 {
            return Err(CAU_THU_TU);
        }
    }
    if dien_tich(&d) < 0.05 {
        return Err("Vùng chọn quá nhỏ — chấm đúng 4 góc tờ giấy");
    }
    Ok(d)
}

/// nan.doi_khung(goc, xoay, ve_goc=True): góc chấm trên ảnh đã xoay → góc theo ảnh gốc.
fn doi_khung_ve_goc(goc: &Goc, xoay: i32) -> Vec<Vec<f64>> {
    let k = usize::try_from(xoay.rem_euclid(360) / 90).unwrap_or(0);
    let doi: Vec<[f64; 2]> = goc
        .iter()
        .map(|&[x, y]| {
            let p = match k {
                1 => [y, 1.0 - x],
                2 => [1.0 - x, 1.0 - y],
                3 => [1.0 - y, x],
                _ => [x, y],
            };
            p.map(|v| lam_tron(v, 4))
        })
        .collect();
    (0..4).map(|i| doi[(i + k) % 4].to_vec()).collect()
}

/// NanVao.goc (`list[list[float]] | None = Field(None, max_length=4)`): None khi không gửi / null. Phần tử không phải mảng số JSON (pydantic
/// tự đổi chữ / true thành số, hay báo lỗi lồng) → nhường.
fn doc_goc(t: &mut Than) -> Option<Vec<Vec<f64>>> {
    let tho = t.tho_gt("goc")?.get().to_string();
    let v: serde_json::Value = match serde_json::from_str(&tho) {
        Ok(v) => v,
        Err(_) => {
            t.nhuong_vi("goc đọc không được");
            return None;
        }
    };
    let ds = match v {
        serde_json::Value::Null => return None,
        serde_json::Value::Array(ds) => ds,
        _ => {
            t.nhuong_vi("goc không phải mảng: lỗi của pydantic");
            return None;
        }
    };
    let mut ra = Vec::with_capacity(ds.len());
    for p in &ds {
        let Some(p) = p.as_array() else {
            t.nhuong_vi("phần tử goc không phải mảng: lỗi lồng của pydantic");
            return None;
        };
        let mut diem = Vec::with_capacity(p.len());
        for x in p {
            match x.as_f64().filter(|v| x.is_number() && v.is_finite()) {
                Some(v) => diem.push(v),
                None => {
                    t.nhuong_vi("số của goc dạng lạ");
                    return None;
                }
            }
        }
        ra.push(diem);
    }
    t.kiem_dai("goc", &ra, 0, 4);
    Some(ra)
}

/// POST /api/v1/tiep-nhan/{id}/trang/{trang_id}/nan {goc: [[x, y] × 4] 0–1 trên ảnh đang hiện | null, rev?} — tiep_nhan.nan_trang.
pub async fn nan(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let trang_id = trang_id(g)?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let rev = doc_rev(&mut t);
    let goc = doc_goc(&mut t);
    t.xong()?;
    let h = match vao_viec(g, id, &mut lap, rev).await? {
        Ok(h) => h,
        Err(tl) => return Ok(tl),
    };
    phai_sua_duoc(&h)?;
    if trang_cua(g, id, trang_id).await?.is_none() {
        return Err(khong_co("Trang này không còn trong hồ sơ — tải lại."));
    }
    let r = sqlx::query("SELECT xoay, goc FROM tn_trang WHERE id = $1")
        .bind(trang_id)
        .fetch_one(&mut *g.kn)
        .await?;
    let xoay: i32 = r.try_get("xoay")?;
    let truoc = doc_json(&r, "goc")?;
    let moi = match goc {
        None => None,
        Some(goc) => {
            let ra = kiem_goc(&goc).and_then(|d| kiem_goc(&doi_khung_ve_goc(&d, xoay)));
            Some(ra.map_err(|cau| loi_422("du_lieu_sai", cau, Some("goc")))?)
        }
    };
    let bia = hinh_bia(g, id).await?;
    // t.goc = goc: SQLAlchemy chỉ ghi khi khác (so ==); None ghi JSON null khi cột đang có giá trị
    // chữ như json.dumps của list số thực Python (repr: `-0.0`, `0.0`)
    let moi_chu = moi.map(|d| {
        let p: Vec<String> = d.iter().map(|p| format!("[{}, {}]", repr(p[0]), repr(p[1]))).collect();
        format!("[{}]", p.join(", "))
    });
    let moi_json: Option<serde_json::Value> = moi_chu
        .as_deref()
        .map(serde_json::from_str)
        .transpose()
        .map_err(|_| Loi::Nhuong("không viết được góc"))?;
    match &moi_json {
        Some(v) => {
            sqlx::query("UPDATE tn_trang SET goc = $2 WHERE id = $1 AND goc IS DISTINCT FROM $2")
                .bind(trang_id)
                .bind(sqlx::types::Json(v))
                .execute(&mut *g.kn)
                .await?;
        }
        None => {
            sqlx::query("UPDATE tn_trang SET goc = 'null'::jsonb WHERE id = $1 AND goc IS NOT NULL AND goc <> 'null'::jsonb")
                .bind(trang_id)
                .execute(&mut *g.kn)
                .await?;
        }
    }
    let doi_bia = sau_doi_bia(g, id, &bia).await?;
    // trước nhật ký / sự kiện: nhường sau khi đã thêm dòng thì bộ đếm id của bản Rust lệch bản Python
    nhuong_neu_doc_bia(g, id, doi_bia).await?;
    let sau = json!({ "trang": trang_id, "goc": moi_json });
    nhat_ky(g, &h, "nan_trang", Some(json!({ "trang": trang_id, "goc": truoc })), Some(sau)).await?;
    sua_va_phat(g, id, "sua").await?;
    // trả lời đọc lại từ CSDL như bản Python: đối tượng TnTrang của nan_trang không còn ai giữ sau khi hàm trả về (bản đồ định danh của
    // phiên chỉ giữ tham chiếu yếu khi đối tượng đã sạch) nên `cac_trang` nạp lại từ JSONB — số nguyên giữ nguyên, `-0.0` thành `0.0`
    // (test_cua_rust_tiep_nhan_anh: nan_so_nguyen_cu, nan_am_khong). Khác thu_hoi: hồ sơ `h` còn được `_ghi` giữ, `chuyen` theo bộ nhớ.
    tra_ho_so(g, &lap, id, |_| Ok(())).await
}

// ------------------------------------------------------------------------------------------------------------ Thu hồi
/// tiep_nhan._viec_mo(…, khoa_hang=True): việc OCR đang mở của phiên (cả các lô `<khoa>#<lô>`), đang chạy trước — khóa mọi dòng khớp như
/// câu của bản Python (không LIMIT).
async fn viec_mo(g: &mut Ghi<'_>, dia_ban_id: i64, khoa: &str) -> Kq<Option<(i64, String)>> {
    let hang = sqlx::query(
        "SELECT id, trang_thai FROM viec WHERE dia_ban_id = $1 AND trang_thai IN ('cho', 'dang_lam')
            AND (khoa_trung = $2 OR starts_with(khoa_trung, $2 || '#')) ORDER BY trang_thai DESC, id FOR UPDATE",
    )
    .bind(dia_ban_id)
    .bind(khoa)
    .fetch_all(&mut *g.kn)
    .await?;
    hang.first().map(|r| Ok((r.try_get("id")?, r.try_get("trang_thai")?))).transpose()
}

/// `x.get('id') != h.id` của Python: 5 == 5.0 == True.
fn la_id(v: &J, id: i64) -> bool {
    match v {
        J::So(s) if la_thuc(s) => thuc(s).is_ok_and(|x| x == id as f64),
        J::So(s) => s.parse::<i64>().is_ok_and(|x| x == id),
        J::Dung(b) => i64::from(*b) == id,
        _ => false,
    }
}

/// Bỏ hồ sơ khỏi việc OCR còn chờ (tiep_nhan.thu_hoi nhánh `bo_khoi_viec`): còn hồ sơ khác thì ghi lại tham_so, hết thì hủy việc
/// (viec.huy); sự kiện `viec` như viec._phat.
async fn bo_khoi_viec(g: &mut Ghi<'_>, viec_id: i64, ts: &J, ho_so_id: i64) -> Kq<()> {
    let cac = match ts.lay("ho_so") {
        J::Ds(ds) => ds.as_slice(),
        v if !v.dung() => &[],
        _ => return Err(Loi::Nhuong("tham_so.ho_so dạng lạ")),
    };
    if cac.iter().any(|x| !x.la_dict()) {
        return Err(Loi::Nhuong("phần tử tham_so.ho_so không phải dict"));
    }
    let con: Vec<&J> = cac.iter().filter(|x| !la_id(x.lay("id"), ho_so_id)).collect();
    if con.is_empty() {
        sqlx::query("UPDATE viec SET trang_thai = 'huy', xong_luc = now(), han_thue = NULL WHERE id = $1")
            .bind(viec_id)
            .execute(&mut *g.kn)
            .await?;
    } else if con.len() != cac.len() {
        // bản Python ghi lại cả dict (json.loads → json.dumps); bản Rust chỉ thay ho_so
        if !so_giu_nguyen(ts) {
            return Err(Loi::Nhuong("tham_so có số thực Python ghi lại khác chữ"));
        }
        sqlx::query("UPDATE viec SET tham_so = jsonb_set(tham_so, '{ho_so}', $2) WHERE id = $1")
            .bind(viec_id)
            .bind(sqlx::types::Json(&con))
            .execute(&mut *g.kn)
            .await?;
    }
    phat_viec(g, viec_id, "sua").await?;
    Ok(())
}

/// Nhánh gỡ PDF khỏi hồ sơ quét của thôn + gỡ kết quả OCR khỏi phiên: bản Rust chỉ làm khi không có gì để gỡ.
async fn khong_co_gi_de_go(g: &mut Ghi<'_>, h: &Hs, thon: &str, ma: &str) -> Kq<()> {
    let khoa = khoa_ma_ho_so(ma);
    let don_vi = loi::chu::ten_don_vi(thon);
    if !don_vi.is_empty() {
        let duong: Vec<String> =
            sqlx::query_scalar("SELECT duong FROM ho_so_quet WHERE dia_ban_id = $1 AND loai = 'gcn' AND don_vi = $2 ORDER BY duong")
                .bind(h.dia_ban_id)
                .bind(&don_vi)
                .fetch_all(&mut *g.kn)
                .await?;
        if duong
            .iter()
            .any(|d| d.split_once('/').is_some_and(|(dau, _)| khoa_ma_ho_so(dau) == khoa))
        {
            return Err(Loi::Nhuong("thu hồi: gỡ PDF khỏi hồ sơ quét của thôn ở bản Python"));
        }
    }
    if let Ok(ten) = cau_hinh::phien::phien_ocr_cua(thon) {
        let co: Option<i64> = sqlx::query_scalar("SELECT id FROM phien_ocr WHERE dia_ban_id = $1 AND ma = $2")
            .bind(h.dia_ban_id)
            .bind(&ten)
            .fetch_optional(&mut *g.kn)
            .await?;
        if co.is_some() {
            return Err(Loi::Nhuong("thu hồi: gỡ kết quả OCR khỏi phiên ở bản Python"));
        }
    }
    Ok(())
}

/// POST /api/v1/tiep-nhan/{id}/thu-hoi {rev?} — hồ sơ Đã chuyển về Chờ chuyển (tiep_nhan.thu_hoi, tu_dong=False).
pub async fn thu_hoi(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let (id, mut lap, rev) = dau_rev(g)?;
    let h = match vao_viec(g, id, &mut lap, rev).await? {
        Ok(h) => h,
        Err(tl) => return Ok(tl),
    };
    kiem_xoa(g, &h, "thu hồi")?;
    if h.trang_thai != "da_chuyen" {
        let cau = format!("Hồ sơ đang {} — chỉ thu hồi hồ sơ Đã chuyển.", ten_thuong(&h.trang_thai));
        return Err(loi_409("chua_chuyen", &cau));
    }
    let r = sqlx::query("SELECT thon, chuyen FROM tn_ho_so WHERE id = $1")
        .bind(id)
        .fetch_one(&mut *g.kn)
        .await?;
    let thon: String = r.try_get("thon")?;
    let cu = doc_json(&r, "chuyen")?;
    cu.dict_hay_trong()?; // dict(h.chuyen or {})
    let cu = if cu.dung() { cu } else { J::Dict(Vec::new()) };
    if cu.lay("don_anh").dung() {
        return Err(loi_409(
            "da_don_anh",
            "Ảnh trang của hồ sơ này đã được dọn — không thu hồi được; chụp hồ sơ mới.",
        ));
    }
    let khoa_v = cau_hinh::phien::phien_ocr_cua(&thon).ok().map(|p| format!("ocr:{p}"));
    let dang = match &khoa_v {
        Some(k) => viec_mo(g, h.dia_ban_id, k).await?,
        None => None,
    };
    if dang.is_some_and(|(_, tt)| tt == "dang_lam") {
        let cap = crate::tuyen::bao_cao_ngay::cap_xa(&mut *g.kn, h.dia_ban_id).await?.2;
        let cau = format!(
            "Hồ sơ đã chuyển, {} {thon} đang chạy OCR — chờ xong rồi thu hồi.",
            loi::thon::chu_thon(cap)
        );
        return Err(crate::loi_api::api(
            StatusCode::CONFLICT,
            "dang_ocr",
            &cau,
            Some(("thon", json!([thon]))),
        ));
    }
    let viec_id = cu.lay("viec_id").clone();
    let v = if viec_id.dung() {
        let J::So(s) = &viec_id else {
            return Err(Loi::Nhuong("chuyen.viec_id không phải số"));
        };
        let vid: i64 = s.parse().map_err(|_| Loi::Nhuong("chuyen.viec_id không phải số nguyên"))?;
        sqlx::query("SELECT id, trang_thai, tham_so FROM viec WHERE id = $1 FOR UPDATE")
            .bind(vid)
            .fetch_optional(&mut *g.kn)
            .await?
    } else {
        None
    };
    let luc = luc_vn(g).await?;
    let mut ket = vec![
        ("luc".to_string(), J::Chu(luc)),
        ("viec_id".to_string(), viec_id),
        ("phien".to_string(), J::Ds(Vec::new())),
    ];
    let cho = match &v {
        Some(v) if v.try_get::<String, _>("trang_thai")? == "cho" => {
            let ts = J::cot(json(v, "tham_so")?)?;
            if !ts.la_dict() {
                return Err(Loi::Nhuong("tham_so của việc không phải dict"));
            }
            (!ts.lay("don_vi").dung()).then_some((v.try_get::<i64, _>("id")?, ts))
        }
        _ => None,
    };
    if let Some((vid, ts)) = cho {
        bo_khoi_viec(g, vid, &ts, id).await?;
        ket.push(("bo_khoi_viec".to_string(), J::Dung(true)));
    } else if let Some(ma) = h.ma.as_deref().filter(|m| !m.is_empty()) {
        khong_co_gi_de_go(g, &h, &thon, ma).await?;
    }
    let ket = J::Dict(ket);
    let truoc_cu: Vec<(String, J)> = ["luc", "viec_id"]
        .iter()
        .filter(|k| cu.co(k))
        .map(|k| (k.to_string(), cu.lay(k).clone()))
        .collect();
    let moi = J::Dict(vec![
        ("ly_do".to_string(), J::Chu(String::new())),
        ("thu_hoi".to_string(), ket.clone()),
        ("truoc".to_string(), J::Dict(truoc_cu)),
    ]);
    sqlx::query("UPDATE tn_ho_so SET trang_thai = 'cho_chuyen', chuyen = $2 WHERE id = $1")
        .bind(id)
        .bind(sqlx::types::Json(&moi))
        .execute(&mut *g.kn)
        .await?;
    let truoc = J::Dict(vec![
        ("trang_thai".to_string(), J::Chu("da_chuyen".into())),
        ("chuyen".to_string(), cu),
    ]);
    nhat_ky(g, &h, "thu_hoi", Some(truoc), Some(J::Dict(vec![("thu_hoi".to_string(), ket)]))).await?;
    sua_va_phat(g, id, "sua").await?;
    // `chuyen` giữ thứ tự khóa của dict vừa gán (bản ghi trong bộ nhớ của bản Python), không phải thứ tự của JSONB
    tra_ho_so(g, &lap, id, |ds| {
        if let Some((_, c)) = ds.iter_mut().find(|(k, _)| k == "chuyen") {
            *c = moi;
        }
        Ok(())
    })
    .await
}

// ------------------------------------------------------------------------------------------------------------ Dọn ảnh cũ
/// tiep_nhan._duong_lam_ro … glob(f'{sha}_*.jpg') của một ảnh.
fn xoa_tep_kho(kho: &Path, sha: &str) {
    // KhoTep.duong: chỉ [0-9a-f]{64}; dạng khác ValueError — việc nền của bản Python dừng ở đó
    let Ok(p) = super::kho::duong(kho, sha) else { return };
    let _ = std::fs::remove_file(p);
    let thu_muc = kho.join(THU_MUC_LAM_RO).join(&sha[..2]);
    let dau = format!("{sha}_");
    if let Ok(cac) = std::fs::read_dir(&thu_muc) {
        for e in cac.flatten() {
            let ten = e.file_name();
            let ten = ten.to_string_lossy();
            if ten.starts_with(&dau) && ten.ends_with(".jpg") {
                let _ = std::fs::remove_file(e.path());
            }
        }
    }
}

/// tiep_nhan.xoa_tep_neu_bo: xóa ảnh `sha` đã dọn khỏi kho tệp nếu không còn dòng `tep` nào của nó — một giao dịch riêng giữ khóa
/// `tep:<sha256>` (tiep_nhan.khoa_tep, pg_advisory_xact_lock) từ lúc xét tới lúc xóa xong: ảnh cùng nội dung đang được gửi lại (bản Python
/// giữ khóa đó từ trước khi ghi tệp tới khi dòng `tep` commit) thì chờ nó xong, thấy dòng `tep` thì giữ tệp.
pub(super) async fn xoa_tep_neu_bo(be: &sqlx::PgPool, kho: &Path, sha: &str) -> Result<bool, sqlx::Error> {
    // Lỗi CSDL thoáng qua (bể kết nối bận/chờ khóa quá hạn lúc máy tải nặng — subset #733:
    // trả lời 200, tep_xoa >= 2 nhưng tệp còn trên đĩa vì lỗi bị nuốt ở chỗ gọi) thì thử lại
    // cả giao dịch tối đa 3 lượt giãn 1/3 giây; lỗi thật lặp lại cả 3 lượt mới ném.
    let mut loi = None;
    for luot in 0..3 {
        if luot > 0 {
            tokio::time::sleep(std::time::Duration::from_secs(if luot == 1 { 1 } else { 3 })).await;
        }
        match xoa_tep_neu_bo_mot_luot(be, kho, sha).await {
            Ok(kq) => return Ok(kq),
            Err(e) => loi = Some(e),
        }
    }
    Err(loi.expect("ba lượt đều lỗi"))
}

async fn xoa_tep_neu_bo_mot_luot(be: &sqlx::PgPool, kho: &Path, sha: &str) -> Result<bool, sqlx::Error> {
    let mut gd = be.begin().await?;
    sqlx::query("SELECT pg_advisory_xact_lock($1)")
        .bind(crate::viec_nen::khoa_chung::so(&["tep", sha]))
        .execute(&mut *gd)
        .await?;
    let con: bool = sqlx::query_scalar("SELECT EXISTS (SELECT 1 FROM tep WHERE sha256 = $1)")
        .bind(sha)
        .fetch_one(&mut *gd)
        .await?;
    if !con {
        let (kho, sha) = (kho.to_path_buf(), sha.to_string());
        let _ = tokio::task::spawn_blocking(move || xoa_tep_kho(&kho, &sha)).await;
    }
    gd.commit().await?;
    Ok(!con)
}

/// POST /api/v1/dia-ban/{id}/tiep-nhan/don-anh {truoc_ngay?} — tiep_nhan.don_anh: bỏ ảnh trang của hồ sơ đã chuyển / đã hủy nhận trước
/// ngày đó (người gửi + quản trị viên), tệp không còn ai dùng thì xóa khỏi bảng `tep` rồi khỏi kho tệp SAU khi ghi xong.
pub async fn don_anh(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let truoc_ngay = match t.tho_gt("truoc_ngay").map(|v| v.get().trim().to_string()) {
        None => None,
        Some(v) if v == "null" => None,
        Some(v) => match serde_json::from_str::<String>(&v)
            .ok()
            .filter(|s| v.starts_with('"') && ngay_thuong(s).is_some())
        {
            Some(s) => Some(s),
            None => {
                t.nhuong_vi("truoc_ngay không phải yyyy-mm-dd: pydantic tự đọc");
                None
            }
        },
    };
    t.xong()?;
    // TRUNG_TAM_NEN_HANG_VIEC=1 (viec.nen_qua_hang — đọc môi trường như bản Python): bản Python xếp việc xoa_anh thay vì xóa tệp sau commit
    // — nhường trước lần ghi đầu
    if std::env::var("TRUNG_TAM_NEN_HANG_VIEC").is_ok_and(|v| v.trim() == "1") {
        return Err(Loi::Nhuong("TRUNG_TAM_NEN_HANG_VIEC=1: bản Python xếp việc xóa ảnh"));
    }
    dia_ban_sua(g, id).await?;
    let kho = kho(g)?;
    if let Some(cu) = g.lap_lai(&mut lap).await? {
        return Ok(cu);
    }
    let r = sqlx::query(
        "SELECT to_char(n, 'YYYY-MM-DD') AS truoc, n > h AS sau FROM (
             SELECT coalesce($1::text::date, h - $2::int) AS n, h FROM (SELECT (clock_timestamp() AT TIME ZONE interval '7 hours')::date AS h) x) y",
    )
    .bind(&truoc_ngay)
    .bind(NGAY_GIU_ANH)
    .fetch_one(&mut *g.kn)
    .await?;
    let truoc: String = r.try_get("truoc")?;
    if r.try_get::<bool, _>("sau")? {
        return Err(loi_422("du_lieu_sai", "Chỉ dọn ảnh của những ngày đã qua.", Some("truoc_ngay")));
    }
    // cùng câu (không ORDER BY) với bản Python: thứ tự hồ sơ quyết định thứ tự sự kiện
    let hang = sqlx::query(
        "SELECT id, nguoi_dung_id, chuyen FROM tn_ho_so WHERE dia_ban_id = $1 AND ngay < $2::text::date
            AND trang_thai IN ('da_chuyen', 'huy') FOR UPDATE",
    )
    .bind(id)
    .bind(&truoc)
    .fetch_all(&mut *g.kn)
    .await?;
    // (hồ sơ, [(trang, tệp)]) của hồ sơ có trang mà người gọi dọn được (xoa_duoc) — đọc và kiểm hết trước lệnh ghi đầu tiên
    let mut duoc = Vec::new();
    for r in &hang {
        let nguoi: Option<i64> = r.try_get("nguoi_dung_id")?;
        if g.ai.la_admin() || nguoi == Some(g.ai.nguoi_id) {
            duoc.push((r.try_get::<i64, _>("id")?, r));
        }
    }
    // tiep_nhan.cac_trang: một câu cho mọi hồ sơ
    let mut trang_cua: HashMap<i64, Vec<(i64, i64)>> = HashMap::new();
    for t in sqlx::query("SELECT id, ho_so_id, tep_id FROM tn_trang WHERE ho_so_id = ANY($1) ORDER BY ho_so_id, loai, stt")
        .bind(duoc.iter().map(|(hs, _)| *hs).collect::<Vec<_>>())
        .fetch_all(&mut *g.kn)
        .await?
    {
        trang_cua
            .entry(t.try_get("ho_so_id")?)
            .or_default()
            .push((t.try_get("id")?, t.try_get("tep_id")?));
    }
    let mut cac = Vec::new();
    for (hs, r) in duoc {
        let Some(trang) = trang_cua.remove(&hs) else { continue };
        let chuyen = doc_json(r, "chuyen")?; // {**(h.chuyen or {}), …}
        if chuyen.dung() && !chuyen.la_dict() {
            return Err(Loi::Nhuong("chuyen không phải dict: bản Python lỗi"));
        }
        cac.push((hs, trang));
    }
    let luc = luc_vn(g).await?;
    let (mut tep, mut so_ho_so, mut so_trang) = (BTreeSet::new(), 0usize, 0usize);
    for (hs, trang) in &cac {
        let hs = *hs;
        let ids: Vec<i64> = trang.iter().map(|t| t.0).collect();
        tep.extend(trang.iter().map(|t| t.1));
        sqlx::query("DELETE FROM tn_trang WHERE id = ANY($1)")
            .bind(&ids)
            .execute(&mut *g.kn)
            .await?;
        (so_ho_so, so_trang) = (so_ho_so + 1, so_trang + trang.len());
        sqlx::query(
            "UPDATE tn_ho_so SET chuyen = CASE WHEN jsonb_typeof(chuyen) = 'object' THEN chuyen ELSE '{}'::jsonb END
                                       || jsonb_build_object('don_anh', $2::text)
              WHERE id = $1",
        )
        .bind(hs)
        .bind(&luc)
        .execute(&mut *g.kn)
        .await?;
        sua_va_phat(g, hs, "sua").await?;
    }
    // tệp còn chỗ khác dùng (GT chép sang hồ sơ khác, hồ sơ chưa dọn…) thì giữ: xóa trong savepoint, lỗi (vướng khóa ngoại…) thì thôi
    let mut xoa = Vec::new();
    for tid in tep {
        sqlx::query("SAVEPOINT banin_don_anh").execute(&mut *g.kn).await?;
        let kq = sqlx::query_scalar::<_, String>("DELETE FROM tep WHERE id = $1 RETURNING sha256")
            .bind(tid)
            .fetch_optional(&mut *g.kn)
            .await;
        match kq {
            Ok(sha) => {
                sqlx::query("RELEASE SAVEPOINT banin_don_anh").execute(&mut *g.kn).await?;
                xoa.extend(sha);
            }
            // `except Exception: lop.rollback()` của bản Python: lỗi nào cũng quay lại savepoint, giữ dòng, đi tiếp
            Err(_) => {
                sqlx::query("ROLLBACK TO SAVEPOINT banin_don_anh").execute(&mut *g.kn).await?;
            }
        }
    }
    #[derive(Serialize)]
    struct Tom {
        truoc_ngay: String,
        ho_so: usize,
        trang: usize,
        tep_xoa: usize,
    }
    let tom = Tom {
        truoc_ngay: truoc,
        ho_so: so_ho_so,
        trang: so_trang,
        tep_xoa: xoa.len(),
    };
    g.nhat_ky(NhatKy {
        hanh_dong: "don_anh",
        doi_tuong: DOI_TUONG,
        doi_tuong_id: None,
        truoc: None::<super::Rong>,
        sau: Some(&tom),
        dia_ban_id: Some(id),
    })
    .await?;
    let mut tl = g.tra_lap(&lap, StatusCode::OK, &tom).await?;
    if !xoa.is_empty() {
        // bản Python xóa tệp sau khi trả lời (BackgroundTasks); ở đây sau commit, trước khi trả lời — chạy hết dù khách đã ngắt; mỗi tệp
        // dưới khóa theo sha256 (xoa_tep_neu_bo)
        let (status, than) = (tl.status, std::mem::take(&mut tl.than));
        let (be, ma) = (g.app.be.clone(), crate::ma_yeu_cau::hien_tai());
        tl.sau = Some(Box::pin(async move {
            let viec = tokio::spawn(crate::ma_yeu_cau::trong(ma, async move {
                for sha in &xoa {
                    if let Err(e) = xoa_tep_neu_bo(&be, &kho, sha).await {
                        // tệp để lại trên đĩa (mồ côi, như khi xóa hỏng); không in sha — chỉ loại lỗi
                        crate::ghi!(
                            "dọn ảnh cũ: bỏ qua một tệp, lỗi CSDL lúc xét / xóa ({})",
                            crate::loi_api::loai_csdl(&e)
                        );
                    }
                }
            }));
            let _ = viec.await;
            Ok((status, than))
        }));
    }
    Ok(tl)
}

#[cfg(test)]
mod test {
    use super::*;

    fn v(g: &[[f64; 2]]) -> Vec<Vec<f64>> {
        g.iter().map(|p| p.to_vec()).collect()
    }

    #[test]
    fn kiem_goc_nhu_nan_py() {
        let g = kiem_goc(&v(&[[-0.005, 0.10004], [1.0, 0.0], [1.01, 1.0], [0.0, 1.0]])).unwrap();
        assert_eq!(g, [[0.0, 0.1], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]]);
        assert_eq!(kiem_goc(&v(&[[0.0, 0.0], [1.0, 0.0], [1.0, 1.0]])), Err(CAU_DU_GOC));
        assert_eq!(
            kiem_goc(&[vec![0.0], vec![1.0, 0.0], vec![1.0, 1.0], vec![0.0, 1.0]]),
            Err(CAU_DU_GOC)
        );
        assert_eq!(
            kiem_goc(&v(&[[0.0, 0.0], [1.02, 0.0], [1.0, 1.0], [0.0, 1.0]])),
            Err("Góc nằm ngoài ảnh — chấm lại trong ảnh")
        );
        assert_eq!(kiem_goc(&v(&[[0.0, 0.0], [0.0, 1.0], [1.0, 1.0], [1.0, 0.0]])), Err(CAU_THU_TU));
        assert_eq!(
            kiem_goc(&v(&[[0.0, 0.0], [0.2, 0.0], [0.2, 0.2], [0.0, 0.2]])),
            Err("Vùng chọn quá nhỏ — chấm đúng 4 góc tờ giấy")
        );
        // -0.0 giữ dấu như max / min / round của Python
        assert!(kiem_goc(&v(&[[-0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]])).unwrap()[0][0].is_sign_negative());
    }

    #[test]
    fn doi_khung_ve_goc_nhu_nan_py() {
        // số chuẩn lấy từ nan.doi_khung(g, xoay, ve_goc=True) của Python
        let g = [[0.1, 0.2], [0.9, 0.1], [0.8, 0.9], [0.2, 0.8]];
        assert_eq!(doi_khung_ve_goc(&g, 0), v(&g));
        assert_eq!(doi_khung_ve_goc(&g, 90), v(&[[0.1, 0.1], [0.9, 0.2], [0.8, 0.8], [0.2, 0.9]]));
        assert_eq!(doi_khung_ve_goc(&g, 180), v(&[[0.2, 0.1], [0.8, 0.2], [0.9, 0.8], [0.1, 0.9]]));
        assert_eq!(doi_khung_ve_goc(&g, 270), v(&[[0.2, 0.2], [0.8, 0.1], [0.9, 0.9], [0.1, 0.8]]));
        assert_eq!(doi_khung_ve_goc(&g, -90), doi_khung_ve_goc(&g, 270));
    }

    #[test]
    fn so_thuc_giu_nguyen_va_id_nhu_python() {
        assert!(so_giu_nguyen(
            &J::doc(r#"{"a": [1, 0.5, 1.0, "x"], "b": 100000000000000000000}"#).unwrap()
        ));
        assert!(!so_giu_nguyen(&J::doc("[1.10]").unwrap()));
        assert!(!so_giu_nguyen(&J::doc("[0.00001]").unwrap()));
        for (s, co) in [
            ("5", true),
            ("5.0", true),
            ("6", false),
            ("\"5\"", false),
            ("true", false),
            ("null", false),
        ] {
            assert_eq!(la_id(&J::doc(s).unwrap(), 5), co, "{s}");
        }
        assert!(la_id(&J::doc("true").unwrap(), 1));
    }
}
