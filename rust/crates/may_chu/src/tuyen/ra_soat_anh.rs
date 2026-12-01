//! Ảnh trang hồ sơ của một dòng Rà soát (trung_tam/routers/ra_soat_anh.py, ho_so.trang_dong) — GĐ5 "đẩy xử lý ảnh sang máy thợ", GĐ E:
//! - GET /api/v1/ra-soat-dong/{id}/trang-anh (tuyến đọc, ở đây): trùng từng byte bản Python. Cỡ ảnh `w` / `h` không dựng ảnh: tính từ cỡ
//!   trang PDF như pdfium ([`crate::pdf_trang`]) rồi làm tròn như pypdfium2 `render` (`ceil(cỡ × SIDE / cạnh dài)`), góc 90 / 270 đổi chiều
//!   như Pillow `rotate(expand=True)`;
//! - GET …/anh?trang= (tuyến tệp, `tep/ra_soat_anh.rs`) dùng chung [`doc`] + [`trang_dong`].
//!
//! Nhường Python khi: kho tệp chưa đặt (503 của bản Python), tệp không có trên đĩa (bản Python tải từ Drive / báo thiếu), PDF lopdf không
//! đọc chắc được (bản Python báo "file hỏng" hay pdfium đọc được), góc trang không phải bội 90, JSON hồ sơ dạng lạ (bản Python lỗi 500 hay
//! đổi kiểu ngầm).

use std::borrow::Cow;
use std::collections::HashMap;
use std::path::{Path, PathBuf};

use loi::gia::{Tu, V};
use loi::py::la_trang;
use loi::quy_tac::la_dong_ddk;
use loi::ui_core::loc;
use loi::ui_core::ra_soat as rs;
use loi::ui_core::vi_tri::{TrangAnh, vi_tri_o};
use sqlx::{PgConnection, Row};

use super::YeuCau;
use super::ra_soat_dong::{self as rd, BanGhi, J};
use crate::loi_api::{Kq, Loi, khong_co};
use crate::pdf_trang::Pdf;
use crate::xac_thuc::{Ai, kiem_quyen};

/// routers/ra_soat._dong
pub(crate) const KHONG_CO_DONG: &str = "Không có dòng rà soát này (có thể đã bị xóa) — đọc lại bảng.";
const LA: Loi = Loi::Nhuong("hồ sơ / trang Rà soát dạng lạ");
/// image_viewer.SIDE: cạnh dài JPEG trang
const SIDE: f64 = 1600.0;

/// Kho tệp (`_kho`): chưa đặt → nhường (bản Python trả 503).
pub(crate) fn goc_kho(p: Option<&PathBuf>) -> Kq<&Path> {
    match p {
        Some(p) if p.is_absolute() => Ok(p),
        _ => Err(Loi::Nhuong("chưa đặt kho tệp / đường dẫn tương đối")),
    }
}

/// Dữ liệu CSDL của `_trang`: dòng, địa bàn, các dòng cùng hồ sơ, JSON hồ sơ, tệp của hồ sơ (tên, số trang, sha256).
pub(crate) struct DuLieu {
    pub bg: BanGhi,
    pub dia_ban_id: i64,
    cung: Vec<BanGhi>,
    ket_qua: Option<String>,
    tep: Vec<(String, i32, String)>,
}

/// routers/ra_soat_anh._trang (phần CSDL): 404 dòng, quyền xem địa bàn, rồi hồ sơ + tệp.
pub(crate) async fn doc(kn: &mut PgConnection, ai: &Ai, id: i64) -> Kq<DuLieu> {
    let Some(bg) = rd::mot(&mut *kn, id).await? else {
        return Err(khong_co(KHONG_CO_DONG));
    };
    let po = rd::phien_ocr(&mut *kn, bg.phien_ocr_id).await?.ok_or(LA)?;
    kiem_quyen(&mut *kn, ai, po.dia_ban_id, false).await?;
    let cung = rd::cung_ho_so(&mut *kn, &bg, false).await?;
    let hs = sqlx::query("SELECT id, ket_qua::text AS ket_qua FROM ho_so WHERE phien_ocr_id = $1 AND ma = $2")
        .bind(bg.phien_ocr_id)
        .bind(&bg.ma_ho_so)
        .fetch_optional(&mut *kn)
        .await?;
    let (ket_qua, tep) = match hs {
        None => (None, Vec::new()),
        Some(h) => {
            let tep =
                sqlx::query("SELECT h.ten, h.so_trang, t.sha256 FROM ho_so_tep h JOIN tep t ON t.id = h.tep_id WHERE h.ho_so_id = $1")
                    .bind(h.try_get::<i64, _>("id")?)
                    .fetch_all(&mut *kn)
                    .await?
                    .iter()
                    .map(|r| Ok((r.try_get("ten")?, r.try_get("so_trang")?, r.try_get("sha256")?)))
                    .collect::<Kq<_>>()?;
            (Some(h.try_get("ket_qua")?), tep)
        }
    };
    Ok(DuLieu {
        bg,
        dia_ban_id: po.dia_ban_id,
        cung,
        ket_qua,
        tep,
    })
}

/// Một trang ảnh của dòng (mục của ho_so.trang_dong).
pub(crate) struct Trang {
    pub kind: &'static str,
    pub page: i64,
    pub label: String,
    pub k: String,
    pub sha256: String,
    pub rotation: i64,
    pub text: String,
    pub text_focus: String,
}

/// `bool(x)` của Python
fn dung(j: &J) -> bool {
    match j {
        J::Rong => false,
        J::Dung(b) => *b,
        J::So(n) => *n != 0,
        J::Thuc(x) => *x != 0.0,
        J::Chu(s) => !s.is_empty(),
        J::Ds(d) => !d.is_empty(),
        J::Tu(t) => !t.is_empty(),
    }
}

fn lay<'a>(t: &'a [(Box<str>, J)], k: &str) -> Option<&'a J> {
    t.iter().rev().find(|(x, _)| &**x == k).map(|(_, v)| v)
}

/// `d.get(k, [])` rồi lặp: thiếu khóa, danh sách, chữ / dict rỗng; dạng khác (lặp ra chữ / khóa rồi `.get` hỏng, None không lặp được) → nhường.
fn ds<'a>(t: &'a [(Box<str>, J)], k: &str) -> Kq<&'a [J]> {
    match lay(t, k) {
        None => Ok(&[]),
        Some(J::Ds(d)) => Ok(d),
        Some(J::Chu(s)) if s.is_empty() => Ok(&[]),
        Some(J::Tu(x)) if x.is_empty() => Ok(&[]),
        Some(_) => Err(LA),
    }
}

fn tu(j: &J) -> Kq<&[(Box<str>, J)]> {
    match j {
        J::Tu(t) => Ok(t),
        _ => Err(LA),
    }
}

/// `x == n` của Python giữa giá trị JSON và số nguyên n (1.0 == 1, True == 1).
fn bang_so(j: &J, n: i64) -> bool {
    match j {
        J::So(k) => *k == n,
        J::Thuc(x) => *x == n as f64,
        J::Dung(b) => i64::from(*b) == n,
        _ => false,
    }
}

/// `int(x or 0) % 360`
fn goc(j: Option<&J>) -> Kq<i64> {
    match j {
        None => Ok(0),
        Some(x) if !dung(x) => Ok(0),
        Some(J::So(n)) => Ok(n.rem_euclid(360)),
        Some(J::Dung(true)) => Ok(1),
        Some(J::Thuc(x)) if x.is_finite() && x.abs() < 1e15 => Ok((x.trunc() as i64).rem_euclid(360)),
        Some(_) => Err(LA),
    }
}

/// `f'{x}'` cho tên file / số trang: chữ, số nguyên; dạng khác (số thực, bool in khác JSON) → nhường.
fn in_chu(j: &J) -> Kq<String> {
    match j {
        J::Chu(s) => Ok(s.to_string()),
        J::So(n) => Ok(n.to_string()),
        _ => Err(LA),
    }
}

/// Một trang của JSON hồ sơ: khóa (file, page) như JSON ghi, góc đã tính, văn bản / văn bản vùng (`None`: giá trị khác kiểu chữ — bản
/// Python chỉ hỏng khi dùng tới, bản Rust nhường lúc đó).
struct TrangJson<'a> {
    file: &'a J,
    page: &'a J,
    goc: i64,
    text: Option<String>,
    focus: Option<String>,
}

/// images.ho_so_pages: mọi trang của JSON hồ sơ (kiểm cả trang không dùng — bản Python dựng cả bảng và lỗi ở trang hỏng); tra theo
/// (file, số trang) lấy mục SAU cùng (dict của Python: khóa trùng thì giá trị sau đè).
fn ho_so_pages(j: &[(Box<str>, J)]) -> Kq<Vec<TrangJson<'_>>> {
    let mut ra = Vec::new();
    for doc in ds(j, "documents")? {
        let doc = tu(doc)?;
        for pg in ds(doc, "pages")? {
            let pg = tu(pg)?;
            let file = lay(doc, "file").unwrap_or(&J::Rong);
            let page = lay(pg, "page").unwrap_or(&J::Rong);
            if matches!(file, J::Ds(_) | J::Tu(_)) || matches!(page, J::Ds(_) | J::Tu(_)) {
                return Err(LA); // khóa không băm được (TypeError)
            }
            // text / text_focus: `pg.get(…) or ''`
            let chu = |k| match lay(pg, k) {
                Some(J::Chu(s)) => Some(s.to_string()),
                Some(x) if dung(x) => None,
                _ => Some(String::new()),
            };
            ra.push(TrangJson {
                file,
                page,
                goc: goc(lay(pg, "rotation"))?,
                text: chu("text"),
                focus: chu("text_focus"),
            });
        }
    }
    Ok(ra)
}

/// image_viewer.tach_file
fn tach_file(v: &V) -> Kq<Vec<String>> {
    let s = match v {
        V::Chu(s) => s.as_str(),
        x if !x.co() => "",
        _ => return Err(LA),
    };
    Ok(s.split(',')
        .map(|f| f.trim_matches(la_trang))
        .filter(|f| !f.is_empty())
        .map(str::to_string)
        .collect())
}

/// image_viewer.nhan_loai
fn nhan_loai(dong: &Tu, kind: &str) -> Kq<&'static str> {
    Ok(match (la_dong_ddk(dong)?, kind) {
        (true, "gcn") => "Đơn ĐKĐĐ",
        (true, _) => "CCCD",
        (false, "gcn") => "GCN",
        (false, _) => "GT",
    })
}

fn khoa(k: &str) -> Cow<'static, str> {
    Cow::Owned(k.to_string())
}

/// images.ho_so_nguon_o / ho_so_khung_o cho dòng `ma_dong`: ({cột: 'file#trang'}, {cột: {k, bbox}}). Kiểm mọi dòng như bản Python lặp cả
/// bảng (dòng không phải dict, `_id` không băm được, `_fields_src` không phải dict, `len()` trên số → nhường).
fn nguon_khung(j: &[(Box<str>, J)], ma_dong: &str) -> Kq<(Tu, Tu)> {
    let (mut nguon, mut khung) = (Tu::default(), Tu::default());
    for r in ds(j, "rows")? {
        let r = tu(r)?;
        let Some(id) = lay(r, "_id").filter(|x| dung(x)) else { continue };
        if matches!(id, J::Ds(_) | J::Tu(_)) {
            return Err(LA);
        }
        let la_dong = matches!(id, J::Chu(s) if &**s == ma_dong);
        let src: &[(Box<str>, J)] = match lay(r, "_fields_src") {
            Some(J::Tu(t)) => t,
            Some(x) if dung(x) => return Err(LA),
            _ => &[],
        };
        let (mut n, mut k) = (Tu::default(), Tu::default());
        let mut da: Vec<&str> = Vec::new();
        for (c, s) in src {
            if da.contains(&&**c) {
                return Err(LA); // khóa trùng trong JSONB không xảy ra
            }
            da.push(c);
            let J::Tu(s) = s else { continue };
            let (file, page) = (lay(s, "file"), lay(s, "page"));
            let co_fp = file.is_some_and(dung) && page.is_some_and(dung);
            if co_fp && la_dong {
                n.0.push((
                    khoa(c),
                    V::Chu(format!(
                        "{}#{}",
                        in_chu(file.unwrap_or(&J::Rong))?,
                        in_chu(page.unwrap_or(&J::Rong))?
                    )),
                ));
            }
            // khung: `b and file and page and len(b) == 4 and all(số 0–1)`
            let Some(b) = lay(s, "bbox").filter(|b| dung(b)) else { continue };
            if !co_fp {
                continue;
            }
            let bon = match b {
                J::Ds(d) if d.len() == 4 => d,
                J::Ds(_) | J::Chu(_) | J::Tu(_) => continue,
                _ => return Err(LA), // len() của số / bool
            };
            let so: Option<Vec<f64>> = bon
                .iter()
                .map(|x| match x {
                    J::So(v) if (0..=1).contains(v) => Some(*v as f64),
                    J::Thuc(v) if (0.0..=1.0).contains(v) => Some(*v),
                    J::Dung(v) => Some(f64::from(u8::from(*v))),
                    _ => None,
                })
                .collect();
            if let (Some(so), true) = (so, la_dong) {
                let kk = format!("{}#{}", in_chu(file.unwrap_or(&J::Rong))?, in_chu(page.unwrap_or(&J::Rong))?);
                let o = Tu(vec![
                    (Cow::Borrowed("k"), V::Chu(kk)),
                    (Cow::Borrowed("bbox"), V::Ds(so.into_iter().map(V::Thuc).collect())),
                ]);
                k.0.push((khoa(c), V::Tu(o)));
            }
        }
        if la_dong {
            (nguon, khung) = (n, k);
        }
    }
    Ok((nguon, khung))
}

/// ho_so.trang_dong → (trang, nguon_o, khung_o, dòng).
pub(crate) fn trang_dong(d: &DuLieu) -> Kq<(Vec<Trang>, Tu, Tu, Tu)> {
    let dong = rd::dong(&d.bg)?;
    let cac = rd::cac_dong(&d.cung)?;
    let (f_gcn, f_gt) = rs::file_anh(&dong, &cac)?;
    let Some(kq) = &d.ket_qua else {
        return Ok((Vec::new(), Tu::default(), Tu::default(), dong));
    };
    let j = rd::doc_json(kq)?;
    let j = tu(&j)?;
    let tep: HashMap<&str, (i32, &str)> = d.tep.iter().map(|(t, n, s)| (t.as_str(), (*n, s.as_str()))).collect();
    let pages = ho_so_pages(j)?;
    let mut trang = Vec::new();
    for (kind, gia_tri) in [("gcn", &f_gcn), ("gt", &f_gt)] {
        let mut cac: Vec<(String, i64, &str)> = Vec::new();
        for f in tach_file(gia_tri)? {
            if let Some((n, sha)) = tep.get(f.as_str()) {
                cac.extend((1..=i64::from(*n)).map(|i| (f.clone(), i, *sha)));
            }
        }
        let ten = nhan_loai(&dong, kind)?;
        let tong = cac.len();
        for (i, (f, n, sha)) in cac.into_iter().enumerate() {
            let t = pages
                .iter()
                .rev()
                .find(|p| matches!(p.file, J::Chu(s) if **s == *f) && bang_so(p.page, n));
            let (rotation, text, text_focus) = match t {
                None => (0, String::new(), String::new()),
                Some(p) => (p.goc, p.text.clone().ok_or(LA)?, p.focus.clone().ok_or(LA)?),
            };
            trang.push(Trang {
                kind,
                k: format!("{f}#{n}"),
                label: format!("{ten} {}/{tong}", i + 1),
                page: n,
                sha256: sha.to_string(),
                rotation,
                text,
                text_focus,
            });
        }
    }
    let (nguon, khung) = nguon_khung(j, &d.bg.ma_dong)?;
    Ok((trang, nguon, khung, dong))
}

/// Đường dẫn tệp `sha256` trong kho; không có trên đĩa → nhường (KhoTep.mo tải từ Drive / KhongCoTep).
pub(crate) fn duong_tep(kho: &Path, sha: &str) -> Kq<PathBuf> {
    if sha.len() != 64 || !sha.bytes().all(|b| b.is_ascii_hexdigit() && !b.is_ascii_uppercase()) {
        return Err(LA);
    }
    let p = kho.join(&sha[..2]).join(&sha[2..4]).join(sha);
    if std::fs::metadata(&p).is_ok_and(|m| m.is_file()) {
        Ok(p)
    } else {
        Err(Loi::Nhuong("tệp không có trên đĩa"))
    }
}

/// Cỡ JPEG bản Python dựng cho trang (thumb_bytes + Pillow rotate(expand=True)).
fn co_anh(pdf: &Pdf, t: &Trang) -> Kq<(i64, i64)> {
    let (w, h) = pdf.co_trang(t.page).ok_or(Loi::Nhuong("lopdf không đọc chắc cỡ trang"))?;
    let (w, h) = (f64::from(w), f64::from(h));
    let s = SIDE / w.max(h).max(1.0);
    let (rw, rh) = ((w * s).ceil(), (h * s).ceil());
    if !(rw >= 1.0 && rh >= 1.0 && rw < 1e9 && rh < 1e9) {
        return Err(Loi::Nhuong("trang rỗng: pdfium báo lỗi"));
    }
    let (rw, rh) = (rw as i64, rh as i64);
    match t.rotation {
        0 | 180 => Ok((rw, rh)),
        90 | 270 => Ok((rh, rw)),
        _ => Err(Loi::Nhuong("góc không phải bội 90: Pillow mở rộng khung")),
    }
}

/// GET /api/v1/ra-soat-dong/{id}/trang-anh
pub async fn trang_anh(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let id = yc.id()?;
    let kho = goc_kho(yc.app.cau_hinh.kho_tep.as_ref())?.to_path_buf();
    let (mut kn, ai) = yc.vao().await?;
    let d = doc(&mut kn, &ai, id).await?;
    kn.tra(&()).await?; // trả kết nối về bể trước khi đọc PDF
    tokio::task::block_in_place(|| than_trang_anh(&d, &kho, id))
}

fn than_trang_anh(d: &DuLieu, kho: &Path, id: i64) -> Kq<Vec<u8>> {
    let (trang, nguon, khung, dong) = trang_dong(d)?;
    let mut pdf: HashMap<&str, Pdf> = HashMap::new();
    let mut ra = Vec::with_capacity(trang.len());
    for (i, t) in trang.iter().enumerate() {
        if !pdf.contains_key(t.sha256.as_str()) {
            let b = std::fs::read(duong_tep(kho, &t.sha256)?).map_err(|_| Loi::Nhuong("không đọc được tệp"))?;
            pdf.insert(&t.sha256, Pdf::mo(&b).ok_or(Loi::Nhuong("lopdf không mở chắc PDF"))?);
        }
        let (w, h) = co_anh(&pdf[t.sha256.as_str()], t)?;
        let focus = (!t.text_focus.is_empty()).then_some(t.text_focus.as_str());
        let muc = loc::loc(&t.text, focus, t.kind == "gcn")?;
        let o = |k: &'static str, v: V| (Cow::Borrowed(k), v);
        ra.push(V::Tu(Tu(vec![
            o("k", V::Chu(t.k.clone())),
            o("kind", V::Chu(t.kind.into())),
            o("label", V::Chu(t.label.clone())),
            o("w", V::So(w)),
            o("h", V::So(h)),
            o("text", V::Chu(t.text.clone())),
            o("text_focus", V::Chu(t.text_focus.clone())),
            o("loc", V::Ds(muc.iter().map(loc::Muc::v).collect())),
            o(
                "url",
                V::Chu(format!(
                    "/api/v1/ra-soat-dong/{id}/anh?trang={i}&v={}-{}",
                    &t.sha256[..12],
                    t.rotation
                )),
            ),
            o("loi", V::Chu(String::new())),
        ])));
    }
    let cac: Vec<TrangAnh> = trang
        .iter()
        .map(|t| TrangAnh {
            k: &t.k,
            kind: t.kind,
            text: &t.text,
        })
        .collect();
    let vi_tri = vi_tri_o(&dong, &cac, &nguon, &khung)?;
    let than = V::Tu(Tu(vec![
        (Cow::Borrowed("trang"), V::Ds(ra)),
        (Cow::Borrowed("vi_tri"), V::Tu(vi_tri)),
    ]));
    Ok(rd::chu_json(&than)?.into_bytes())
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn goc_nhu_int_python() {
        assert_eq!(goc(None).unwrap(), 0);
        assert_eq!(goc(Some(&J::So(-90))).unwrap(), 270);
        assert_eq!(goc(Some(&J::So(450))).unwrap(), 90);
        assert_eq!(goc(Some(&J::Thuc(90.7))).unwrap(), 90);
        assert_eq!(goc(Some(&J::Thuc(-0.5))).unwrap(), 0);
        assert_eq!(goc(Some(&J::Dung(true))).unwrap(), 1);
        assert_eq!(goc(Some(&J::Chu("".into()))).unwrap(), 0);
        assert!(goc(Some(&J::Chu("90".into()))).is_err());
    }

    #[test]
    fn tach_file_nhu_python() {
        assert_eq!(tach_file(&V::Chu(" a.pdf , ,b.pdf\u{1f}".into())).unwrap(), ["a.pdf", "b.pdf"]);
        assert!(tach_file(&V::Chu(String::new())).unwrap().is_empty());
        assert!(tach_file(&V::So(3)).is_err());
    }
}
