//! PUT /api/v1/nhap/phien-ocr/{id}/bang/{tên} (routers/nhap.bang_ra_soat): một bảng rà soát của máy quản trị (`day_len`) vào
//! `ra_soat_dong` — như `RS.dong_tu_json` từng dòng (ngày `{"ngay": …}`, ô vàng thành tập) rồi `RS.nhap_bang`: bảng đã có dòng mà không
//! `ghi_de` → 422 `khong_nhap_duoc`; có thì so theo ID dòng — sửa khi khác (giữ id, `phien_ban` + 1), thêm dòng mới (dòng không ID thành
//! `<mã hồ sơ>#tay<n>`), xóa dòng không còn. Thứ tự lệnh như một lần flush của SQLAlchemy (lịch sử từng ô do trigger ghi theo thứ tự đó):
//! UPDATE theo id, INSERT theo thứ tự gửi, DELETE theo id. Một dòng nhật ký `nhap` không người làm + sự kiện `nhap`, rồi dòng `day_len`.
//!
//! Nhường Python: ngày `{"ngay": …}` viết khác `yyyy-mm-dd` (năm từ 1000 — `date.fromisoformat` của Python 3.11 nhận nhiều cách viết), ô
//! vàng không phải danh sách chữ (`set(…)` của chuỗi / dict, `sorted` trộn kiểu), ô báo cáo / phần máy ghi / ID / mã hồ sơ / ghi chú kiểu
//! mà `str()` / cột chữ của Python xử lý theo cách riêng (danh sách, dict), chữ dài hơn cột hay có NUL, ô có NUL (Python lỗi CSDL) — mọi
//! chỗ nhường đều trước UPDATE đầu tiên.

use std::borrow::Cow;
use std::collections::{HashMap, HashSet};

use hyper::StatusCode;
use loi::gia::{Tu, V};
use loi::ngay::Ngay;
use loi::py;
use loi::ui_core::ra_soat::DATA_COLUMNS;
use serde::Serialize;
use sqlx::Row;

use super::nhap::{bang, cot_j, day_len, ghi_day_len, jsonb, phat, sai};
use super::nhap_chung::{ds_dict, json, khong_nhap_duoc, nhat_ky_khong_nguoi, vua_cot};
use super::{Ghi, TraLoi, tra};
use crate::json_py::ngay_thuong;
use crate::loi_api::{Kq, Loi, khong_co};
use crate::tuyen::ban_do::json::J;
use crate::tuyen::ra_soat_dong::{COT_MAY, KHONG_COT, STATUSES, gia_tri_tu_dong, ma_dong_tay};

/// routers/nhap.REVIEW_TABLE_RE `^ra_soat[\w.\-]*\.xlsx$` — đoạn `{ten}` của đường dẫn chỉ có A-Z a-z 0-9 _ . - nên `\w` chỉ còn phần ASCII.
fn ten_bang_dung(ten: &str) -> bool {
    ten.strip_prefix("ra_soat")
        .and_then(|x| x.strip_suffix(".xlsx"))
        .is_some_and(|giua| giua.bytes().all(|b| b.is_ascii_alphanumeric() || matches!(b, b'_' | b'.' | b'-')))
}

/// Một dòng sau `RS.dong_tu_json` + `_id` / `_ma_ho_so` thành chữ, `_trang_thai` mặc định ''.
pub(super) struct DongBang {
    pub(super) o: Tu,
    pub(super) vang: Vec<String>,
    pub(super) id: String,
    pub(super) ma_ho_so: String,
}

/// `RS.giai_ma` của ô là dict: `date.fromisoformat(v['ngay'])`. Err(()) = KeyError / TypeError / ValueError của bản Python (422).
fn giai_ma(v: &J) -> Kq<Result<V, ()>> {
    match v.lay("ngay") {
        None | Some(J::Rong | J::Dung(_) | J::So(_) | J::Thuc(_) | J::Ds(_) | J::Tu(_)) => Ok(Err(())),
        Some(J::Chu(s)) => match ngay_thuong(s) {
            Some((y, m, d)) => {
                let so = |t: &str| t.parse::<i64>().map_err(|_| Loi::Nhuong("ngày lạ"));
                let n = Ngay::moi(so(y)?, so(m)?, so(d)?).ok_or(Loi::Nhuong("ngày lạ"))?;
                Ok(Ok(V::Ngay(n)))
            }
            None => Err(Loi::Nhuong("ngày viết khác yyyy-mm-dd (date.fromisoformat của Python)")),
        },
    }
}

/// `RS.dong_tu_json(d)`. Err(()) = lỗi Python bắt thành 422.
pub(super) fn tu_json(d: &J) -> Kq<Result<(Tu, Vec<String>), ()>> {
    let J::Tu(cap) = d else {
        return Err(Loi::Nhuong("dòng không phải dict"));
    };
    let mut o = Tu::default();
    let mut vang = Vec::new();
    for (k, v) in cap {
        if k.as_ref() == "_yellow" {
            vang = match v {
                J::Ds(ds) => {
                    let mut ra = Vec::with_capacity(ds.len());
                    for x in ds {
                        match x {
                            J::Chu(s) => ra.push(s.to_string()),
                            J::Ds(_) | J::Tu(_) => return Ok(Err(())), // phần tử không băm được: TypeError
                            _ => return Err(Loi::Nhuong("ô vàng có phần tử không phải chữ (sorted trộn kiểu)")),
                        }
                    }
                    ra.sort_unstable();
                    ra.dedup();
                    ra
                }
                J::Rong | J::Dung(_) | J::So(_) | J::Thuc(_) => return Ok(Err(())), // set(None / số): TypeError
                _ => return Err(Loi::Nhuong("ô vàng là chuỗi / dict (set() của Python)")),
            };
            continue;
        }
        let gt = match v {
            J::Tu(_) => match giai_ma(v)? {
                Ok(x) => x,
                Err(()) => return Ok(Err(())),
            },
            x => x.v(),
        };
        o.0.push((Cow::Owned(k.to_string()), gt));
    }
    Ok(Ok((o, vang)))
}

/// `RS.may_tu_dong(dong)` → dict JSON.
pub(super) fn may_tu_dong(d: &DongBang) -> Kq<J> {
    let mut may: Vec<(Box<str>, J)> = Vec::new();
    for k in COT_MAY {
        if let Some(v) = d.o.lay(k).filter(|v| v.co()) {
            may.push((k.into(), J::Chu(v.str()?.into())));
        }
    }
    if !d.vang.is_empty() {
        may.push(("_yellow".into(), J::Ds(d.vang.iter().map(|s| J::Chu(s.as_str().into())).collect())));
    }
    let thieu: Vec<J> = DATA_COLUMNS
        .iter()
        .filter(|(c, _)| d.o.lay(c).is_none())
        .map(|(c, _)| J::Chu((*c).into()))
        .collect();
    if !thieu.is_empty() {
        may.push((KHONG_COT.into(), J::Ds(thieu)));
    }
    Ok(J::Tu(may))
}

/// Phần sẽ ghi của một dòng (các cột so của `nhap_bang`).
struct GiaTri {
    ma_ho_so: String,
    trang_thai: String,
    ghi_chu: String,
    gia_tri: J,
    may: J,
    /// chữ JSONB của `gia_tri` / `may`, tính lúc dựng: ô có NUL nhường trước UPDATE đầu tiên (trigger `lich_su` chưa chạy)
    gia_tri_s: String,
    may_s: String,
}

/// Bản ghi đang có của bảng.
struct Cu {
    id: i64,
    ma_dong: String,
    ma_ho_so: String,
    trang_thai: String,
    ghi_chu: String,
    gia_tri: J,
    may: J,
}

impl Cu {
    fn khac(&self, g: &GiaTri) -> Kq<bool> {
        Ok(self.ma_ho_so != g.ma_ho_so
            || self.trang_thai != g.trang_thai
            || self.ghi_chu != g.ghi_chu
            || !bang(&self.gia_tri, &g.gia_tri)?
            || !bang(&self.may, &g.may)?)
    }
}

/// Một dòng đã chuẩn bị (không còn `V` — qua được điểm chờ): ID, mã hồ sơ đã strip, trạng thái (và có thuộc STATUSES không), phần ghi
/// (ghi chú, gia_tri, may) — lỗi của phần ghi chỉ nổ khi vòng nhập tới dòng đó (như bản Python: câu dừng của dòng trước thắng).
struct Pre {
    id: String,
    ma: String,
    trang_thai: String,
    tt_hop: bool,
    phan: Result<(String, J, J), &'static str>,
}

/// `RS.dong_tu_json` mọi dòng, `_id` / `_ma_ho_so` thành chữ, rồi phần mỗi dòng mà `nhap_bang` tính. Err(()) = 422 của tuyến.
fn chuan_bi(dong: &[J]) -> Kq<Result<Vec<Pre>, ()>> {
    let mut cac = Vec::with_capacity(dong.len());
    for d in dong {
        let Ok((o, vang)) = tu_json(d)? else { return Ok(Err(())) };
        cac.push((o, vang));
    }
    let mut ra = Vec::with_capacity(cac.len());
    for (o, vang) in cac {
        let chu = |k: &str| o.lay(k).map_or(Ok(String::new()), V::str_hoac);
        let (id, ma_ho_so) = (chu("_id")?, chu("_ma_ho_so")?);
        // setdefault('_trang_thai', ''); giá trị khác chữ không bao giờ thuộc STATUSES — câu hiện str() của nó
        let (trang_thai, la_chu) = match o.lay("_trang_thai") {
            None => (String::new(), true),
            Some(V::Chu(s)) => (s.clone(), true),
            Some(x) => (x.str()?, false),
        };
        let d = DongBang { o, vang, id, ma_ho_so };
        let phan = (|| -> Kq<(String, J, J)> {
            let ghi_chu = match d.o.lay("_ghi_chu_kiem") {
                Some(V::Chu(s)) => s.clone(),
                Some(v) if v.co() => return Err(Loi::Nhuong("ghi chú kiểu khác chữ")),
                _ => String::new(),
            };
            Ok((ghi_chu, J::tu_v(&gia_tri_tu_dong(&d.o)?)?, may_tu_dong(&d)?))
        })()
        .map_err(|_| "phần ghi dạng lạ");
        ra.push(Pre {
            tt_hop: la_chu && STATUSES.contains(&trang_thai.as_str()),
            ma: py::cat(&d.ma_ho_so).to_string(),
            id: d.id,
            trang_thai,
            phan,
        });
    }
    Ok(Ok(ra))
}

pub async fn bang_ra_soat(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct Ra {
        so_dong: usize,
    }
    #[derive(Serialize)]
    struct TomTat<'a> {
        phien_ocr_id: i64,
        phien: &'a str,
        bang: &'a str,
        so_dong: usize,
        ghi_de: bool,
    }
    #[derive(Serialize)]
    struct Sau<'a> {
        #[serde(flatten)]
        tom_tat: &'a TomTat<'a>,
        them: usize,
        sua: usize,
        xoa: usize,
    }
    #[derive(Serialize)]
    struct Truoc {
        so_dong: i64,
    }
    #[derive(Serialize)]
    struct DayLen<'a> {
        phien: &'a str,
        bang: &'a str,
        so_dong: usize,
        ghi_de: bool,
    }
    day_len(g).await?;
    let po_id = g.id()?;
    let ten = g.ma()?;
    let mut t = g.than()?;
    let dong = ds_dict(&mut t, "dong")?;
    let co = t.co_khong("ghi_de");
    let ghi_de = t.mac_dinh("ghi_de", co, false);
    t.xong()?;
    let po = sqlx::query("SELECT dia_ban_id, ma FROM phien_ocr WHERE id = $1")
        .bind(po_id)
        .fetch_optional(&mut *g.kn)
        .await?
        .ok_or_else(|| khong_co("Không có phiên OCR này."))?;
    let (db, ma_phien): (i64, String) = (po.try_get("dia_ban_id")?, po.try_get("ma")?);
    if !ten_bang_dung(ten) || ten.chars().count() > 200 {
        return Err(sai("Tên bảng rà soát phải dạng ra_soat….xlsx.", "ten"));
    }
    let Ok(ds) = chuan_bi(&dong)? else {
        return Err(sai("Dòng bảng rà soát gửi lên sai dạng.", "dong"));
    };
    // RS.nhap_bang (phiên của bảng là `po`: cùng địa bàn + mã)
    let cu_dem: i64 = sqlx::query_scalar("SELECT count(*) FROM ra_soat_dong WHERE phien_ocr_id = $1 AND bang = $2")
        .bind(po_id)
        .bind(ten)
        .fetch_one(&mut *g.kn)
        .await?;
    if cu_dem > 0 && !ghi_de {
        return Err(khong_nhap_duoc(&format!(
            "Bảng {ten} của phiên {ma_phien} đã có {cu_dem} dòng trong CSDL — không nhập đè. Muốn bỏ hết dòng trên máy chủ (kể cả phần đã kiểm ở đó) và nhập lại từ file: thêm --ghi-de."
        )));
    }
    let mut co_san: Vec<Cu> = Vec::new();
    if cu_dem > 0 {
        let rows = sqlx::query(
            "SELECT id, ma_dong, ma_ho_so, trang_thai, ghi_chu, gia_tri::text AS gia_tri, may::text AS may FROM ra_soat_dong
              WHERE phien_ocr_id = $1 AND bang = $2 ORDER BY id FOR UPDATE",
        )
        .bind(po_id)
        .bind(ten)
        .fetch_all(&mut *g.kn)
        .await?;
        for r in &rows {
            co_san.push(Cu {
                id: r.try_get("id")?,
                ma_dong: r.try_get("ma_dong")?,
                ma_ho_so: r.try_get("ma_ho_so")?,
                trang_thai: r.try_get("trang_thai")?,
                ghi_chu: r.try_get("ghi_chu")?,
                gia_tri: cot_j(r, "gia_tri")?.unwrap_or(J::Rong),
                may: cot_j(r, "may")?.unwrap_or(J::Rong),
            });
        }
    }
    let mut da_co: HashSet<String> = ds.iter().filter(|d| !d.id.is_empty()).map(|d| d.id.clone()).collect();
    let mut dem: Vec<(&str, usize)> = Vec::new();
    for d in ds.iter().filter(|d| !d.id.is_empty()) {
        match dem.iter_mut().find(|x| x.0 == d.id) {
            Some(x) => x.1 += 1,
            None => dem.push((&d.id, 1)),
        }
    }
    let mut trung: Vec<&str> = dem.iter().filter(|x| x.1 > 1).map(|x| x.0).collect();
    trung.sort_unstable();
    if !trung.is_empty() {
        let dau: Vec<&str> = trung.iter().take(5).copied().collect();
        let them = if trung.len() > 5 { "…" } else { "" };
        return Err(khong_nhap_duoc(&format!(
            "Bảng {ten}: ID dòng trùng nhau ({}{them}) — sửa trong Excel rồi nhập lại.",
            dau.join(", ")
        )));
    }
    let mut cho: HashMap<String, usize> = co_san.iter().enumerate().map(|(i, c)| (c.ma_dong.clone(), i)).collect();
    let mut con = vec![true; co_san.len()];
    let mut sua: Vec<(i64, GiaTri)> = Vec::new();
    let mut them: Vec<(String, GiaTri)> = Vec::new();
    for d in &ds {
        let ma = d.ma.clone();
        if ma.is_empty() {
            return Err(khong_nhap_duoc(&format!(
                "Bảng {ten}: có dòng không có Mã hồ sơ (ID \"{}\") — điền trong Excel rồi nhập lại.",
                d.id
            )));
        }
        if !d.tt_hop {
            let ten_dong = if d.id.is_empty() { ma.as_str() } else { d.id.as_str() };
            return Err(khong_nhap_duoc(&format!(
                "Bảng {ten}: dòng {ten_dong} có trạng thái \"{}\" — phải là một trong {}.",
                d.trang_thai,
                STATUSES.join(", ")
            )));
        }
        let ma_dong = if d.id.is_empty() {
            let m = ma_dong_tay(&ma, da_co.iter().map(String::as_str))?;
            da_co.insert(m.clone());
            m
        } else {
            d.id.clone()
        };
        let (ghi_chu, gia_tri, may) = match &d.phan {
            Ok(x) => x.clone(),
            Err(_) => return Err(Loi::Nhuong("ô / ghi chú / phần máy ghi dạng bản Rust không ghi trùng Python")),
        };
        let (gia_tri_s, may_s) = (jsonb(&gia_tri)?, jsonb(&may)?);
        let gt = GiaTri {
            gia_tri,
            may,
            gia_tri_s,
            may_s,
            ma_ho_so: ma,
            trang_thai: d.trang_thai.clone(),
            ghi_chu,
        };
        vua_cot(&ma_dong, 300)?;
        vua_cot(&gt.ma_ho_so, 250)?;
        vua_cot(&gt.ghi_chu, usize::MAX)?;
        match cho.remove(&ma_dong).and_then(|i| co_san.get(i).map(|c| (i, c))) {
            None => them.push((ma_dong, gt)),
            Some((i, c)) => {
                if let Some(x) = con.get_mut(i) {
                    *x = false;
                }
                if c.khac(&gt)? {
                    sua.push((c.id, gt));
                }
            }
        }
    }
    // một flush của SQLAlchemy: UPDATE theo id, INSERT theo thứ tự thêm, DELETE theo id
    sua.sort_by_key(|x| x.0);
    for (id, gt) in &sua {
        sqlx::query(
            "UPDATE ra_soat_dong SET ma_ho_so = $2, trang_thai = $3, ghi_chu = $4, gia_tri = $5::jsonb, may = $6::jsonb,
                    phien_ban = phien_ban + 1, sua_luc = now() WHERE id = $1",
        )
        .bind(id)
        .bind(&gt.ma_ho_so)
        .bind(&gt.trang_thai)
        .bind(&gt.ghi_chu)
        .bind(&gt.gia_tri_s)
        .bind(&gt.may_s)
        .execute(&mut *g.kn)
        .await?;
    }
    for (ma_dong, gt) in &them {
        sqlx::query(
            "INSERT INTO ra_soat_dong (phien_ocr_id, bang, ma_dong, ma_ho_so, trang_thai, ghi_chu, gia_tri, may)
             VALUES ($1, $2, $3, $4, $5, $6, $7::jsonb, $8::jsonb)",
        )
        .bind(po_id)
        .bind(ten)
        .bind(ma_dong)
        .bind(&gt.ma_ho_so)
        .bind(&gt.trang_thai)
        .bind(&gt.ghi_chu)
        .bind(&gt.gia_tri_s)
        .bind(&gt.may_s)
        .execute(&mut *g.kn)
        .await?;
    }
    let xoa: Vec<i64> = co_san.iter().zip(&con).filter(|(_, x)| **x).map(|(c, _)| c.id).collect();
    for id in &xoa {
        sqlx::query("DELETE FROM ra_soat_dong WHERE id = $1")
            .bind(id)
            .execute(&mut *g.kn)
            .await?;
    }
    let n = ds.len();
    let tom_tat = TomTat {
        phien_ocr_id: po_id,
        phien: &ma_phien,
        bang: ten,
        so_dong: n,
        ghi_de: cu_dem > 0,
    };
    let sau = Sau {
        tom_tat: &tom_tat,
        them: them.len(),
        sua: sua.len(),
        xoa: xoa.len(),
    };
    let truoc = (cu_dem > 0).then(|| json(&Truoc { so_dong: cu_dem })).transpose()?;
    nhat_ky_khong_nguoi(g, "nhap", "ra_soat_bang", Some(po_id.to_string()), truoc, Some(json(&sau)?), db).await?;
    phat(g, "nhap", "ra_soat_bang", po_id, db, &tom_tat).await?;
    let day = DayLen {
        phien: &ma_phien,
        bang: ten,
        so_dong: n,
        ghi_de,
    };
    ghi_day_len(g, "ra_soat_bang", db, &day).await?;
    tra(StatusCode::OK, &Ra { so_dong: n })
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn ten_bang() {
        for t in ["ra_soat.xlsx", "ra_soat_moi_1.xlsx", "ra_soat-a.b.xlsx", "ra_soat..xlsx"] {
            assert!(ten_bang_dung(t), "{t}");
        }
        for t in ["ra_soat.xls", "ra_soatxlsx", "x_ra_soat.xlsx", "ra_soat.xlsx.bak", ".xlsx"] {
            assert!(!ten_bang_dung(t), "{t}");
        }
    }
}
