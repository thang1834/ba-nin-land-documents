//! Phần đọc của việc OCR trước / sau Bước 4 và tóm tắt nhật ký của việc chạy script lỗi — tới 29/11/2026 là trợ giúp Python
//! `python -m trung_tam.tho_phu` (`truoc` / `sau` / `tom-tat`), nay làm thẳng bằng Rust, cùng kết quả với bản Python
//! (`trung_tam/tho.py`):
//!
//! - [`thu_muc_phien`] + [`doc_cac_bang`]: thư mục phiên trong vùng tạm, mọi bảng rà soát của phiên (`tho.doc_cac_bang`: `read_review(full
//!   =True)` qua crate `so_sach`). Bảng lúc trước Bước 4 giữ trong bộ nhớ (bản Python cất pickle) để so đúng kiểu ô.
//! - [`doi_bang`]: phần khác nhau của các bảng sau Bước 4 (`tho.doi_bang`: `may_tho._phang_dong`, `ra_soat.dong_ra_json`).
//! - [`ho_so_de_gui`]: phần đọc của `day_len.day_ho_so` cho các JSON hồ sơ vừa đổi (lô gửi, {sha256: file}, dòng bỏ qua); số trang PDF
//!   như pypdfium2 ([`crate::pdf`]).
//! - [`dong_loi`]: `may_tho.tom_tat_nhat_ky(log)['dong_loi']` (`tien_trinh.summarize_log` + `thong_bao.message_from_log_line`).
//!
//! Dạng bản Rust chưa đọc chắc như bản Python (bảng rà soát `so_sach::Loi::KhongChac`, ô kiểu lạ): việc báo lỗi (thử lại được) kèm lý do
//! trong nhật ký máy thợ — không còn bản Python để nhường.

use std::collections::{HashMap, HashSet};
use std::path::{Path, PathBuf};
use std::sync::LazyLock;

use cau_hinh::json::{J, Tu};
use cau_hinh::{phien, tep};
use loi::gia::{self, V};
use regex::Regex;
use so_sach::ra_soat::COT;

use crate::may_chu::{Kq, Loi};
use crate::{pdf, py};

/// `ra_soat.COT_MAY`: phần máy ghi (chữ) của một dòng bảng
const COT_MAY: [&str; 6] = ["_phan_loai", "_rel", "_issues", "_file_gcn", "_file_gt", "_so_trang"];
/// `ra_soat.KHONG_COT`
const KHONG_COT: &str = "_khong_cot";

fn khac(cau: impl Into<String>) -> Loi {
    Loi::Khac(cau.into())
}

/// Ngoại lệ Python không bắt: "Tên: câu".
fn py_loi(e: &cau_hinh::Loi) -> Loi {
    khac(format!("{}: {e}", e.ten()))
}

fn loi_gia(e: &loi::Loi) -> Loi {
    khac(format!("dòng bảng rà soát bản Rust chưa đọc chắc ({e})"))
}

/// `cfg.thu_muc_dot(ma_phien, dot_dir=cfg.duong_dan(goc, ma_dia_ban)['DOT_DIR'])['DOT']`
pub fn thu_muc_phien(goc: &Path, ma_dia_ban: &str, ma_phien: &str) -> Kq<PathBuf> {
    let db = cau_hinh::duong_dan::cua_dia_ban(goc, ma_dia_ban).map_err(|e| py_loi(&e))?;
    Ok(cau_hinh::duong_dan::thu_muc_dot(ma_phien, &db.dot).map_err(|e| py_loi(&e))?.dot)
}

// ---------------------------------------------------------------- bảng rà soát
/// Một bảng rà soát: {ID dòng: dòng} theo thứ tự bảng (ID trùng: dòng sau thay, giữ chỗ của dòng đầu — như dict).
pub struct Bang {
    /// `config.khoa_bang(tên file)`
    pub ten: String,
    pub dong: Vec<(String, gia::Tu)>,
}

impl Bang {
    fn cho(&self) -> HashMap<&str, usize> {
        self.dong.iter().enumerate().map(|(i, (k, _))| (k.as_str(), i)).collect()
    }
}

/// `tho.doc_cac_bang(dot)`: mọi bảng rà soát ngay trong thư mục phiên (bảng chính trước).
pub fn doc_cac_bang(dot: &Path) -> Kq<Vec<Bang>> {
    let mut ra: Vec<Bang> = Vec::new();
    for f in phien::cac_bang_ra_soat(dot) {
        let ds = so_sach::ra_soat::doc(&f, true).map_err(|e| match e {
            so_sach::Loi::Py(e) => py_loi(&e),
            so_sach::Loi::KhongChac(c) => khac(format!("bảng rà soát {} bản Rust chưa đọc chắc: {c}", tep::ten(&f))),
        })?;
        let mut b = Bang {
            ten: phien::khoa_bang(&tep::ten(&f)),
            dong: Vec::new(),
        };
        let mut cho: HashMap<String, usize> = HashMap::new();
        for d in ds {
            let id = d.lay("_id").map_or(Ok(String::new()), V::str_hoac).map_err(|e| loi_gia(&e))?;
            match cho.get(&id) {
                Some(&i) => {
                    if let Some(x) = b.dong.get_mut(i) {
                        x.1 = d;
                    }
                }
                None => {
                    cho.insert(id.clone(), b.dong.len());
                    b.dong.push((id, d));
                }
            }
        }
        match ra.iter_mut().find(|x| x.ten == b.ten) {
            Some(x) => x.dong = b.dong,
            None => ra.push(b),
        }
    }
    Ok(ra)
}

/// `ra_soat.ma_hoa(v)` cho phép so: ngày giữ là ngày ({"ngay": …} chỉ bằng ngày), ô trống → None, số giữ, còn lại `str(v)`.
fn ma_hoa(v: Option<&V>) -> Kq<Option<V>> {
    let Some(v) = v else { return Ok(None) };
    Ok(match v.that() {
        V::Rong => None,
        V::Chu(s) if s.is_empty() => None,
        V::Ngay(n) => Some(V::Ngay(*n)),
        x @ (V::So(_) | V::Thuc(_)) => Some(x.clone()),
        x => Some(V::Chu(x.str().map_err(|e| loi_gia(&e))?)),
    })
}

/// `may_tho._phang_dong(d)`: (khóa, giá trị) của trạng thái, ghi chú, ô dữ liệu (`gia_tri_tu_dong`) và phần máy (`may_tu_dong`).
fn phang(d: &gia::Tu) -> Kq<Vec<(String, V)>> {
    let mut ra = vec![
        ("t".to_string(), d.lay("_trang_thai").cloned().unwrap_or_default()),
        (
            "g".to_string(),
            d.lay("_ghi_chu_kiem")
                .filter(|v| v.co())
                .cloned()
                .unwrap_or_else(|| V::Chu(String::new())),
        ),
    ];
    for (c, _) in COT {
        if let Some(m) = ma_hoa(d.lay(c))? {
            ra.push((format!("c:{c}"), m));
        }
    }
    for k in COT_MAY {
        if let Some(v) = d.lay(k).filter(|v| v.co()) {
            ra.push((format!("m:{k}"), V::Chu(v.str().map_err(|e| loi_gia(&e))?)));
        }
    }
    if let Some(v) = d.lay("_yellow").filter(|v| v.co()) {
        let mut s: Vec<String> = v
            .ds()
            .map_err(|e| loi_gia(&e))?
            .iter()
            .map(|x| x.chu().map(str::to_string).ok_or_else(|| khac("ô vàng không phải chữ")))
            .collect::<Kq<_>>()?;
        s.sort();
        ra.push(("m:_yellow".to_string(), V::Ds(s.into_iter().map(V::Chu).collect())));
    }
    let vang: Vec<V> = COT
        .iter()
        .filter(|(c, _)| d.lay(c).is_none())
        .map(|(c, _)| V::Chu((*c).to_string()))
        .collect();
    if !vang.is_empty() {
        ra.push((format!("m:{KHONG_COT}"), V::Ds(vang)));
    }
    Ok(ra)
}

/// `a == b` của Python (danh sách so từng phần tử).
fn bang_nhau(a: &V, b: &V) -> Kq<bool> {
    match (a.that(), b.that()) {
        (V::Ds(x), V::Ds(y)) => {
            if x.len() != y.len() {
                return Ok(false);
            }
            for (p, q) in x.iter().zip(y) {
                if !bang_nhau(p, q)? {
                    return Ok(false);
                }
            }
            Ok(true)
        }
        (V::Ds(_), _) | (_, V::Ds(_)) => Ok(false),
        _ => a.bang(b).map_err(|e| loi_gia(&e)),
    }
}

/// `_phang_dong(a) != _phang_dong(b)` (so dict: không kể thứ tự khóa).
fn khac_nhau(a: &gia::Tu, b: &gia::Tu) -> Kq<bool> {
    let (pa, pb) = (phang(a)?, phang(b)?);
    if pa.len() != pb.len() {
        return Ok(true);
    }
    for (k, x) in &pa {
        match pb.iter().find(|(kb, _)| kb == k) {
            Some((_, y)) if bang_nhau(x, y)? => {}
            _ => return Ok(true),
        }
    }
    Ok(false)
}

/// Giá trị ô → JSON như `json.dumps` (bộ thành danh sách); ngày lồng trong danh sách / dict: bản Python không gửi được → lỗi.
fn v_json(v: &V) -> Kq<J> {
    Ok(match v.that() {
        V::Rong => J::Rong,
        V::Dung(b) => J::Dung(*b),
        V::So(n) => J::Nguyen(*n),
        V::Thuc(x) => J::Thuc(*x),
        V::Chu(s) => J::Chu(s.clone()),
        V::Ds(d) | V::Bo(d) => J::Ds(d.iter().map(v_json).collect::<Kq<_>>()?),
        V::Tu(t) => J::Tu(Tu(t.0.iter().map(|(k, x)| Ok((k.to_string(), v_json(x)?))).collect::<Kq<_>>()?)),
        V::Ngay(_) | V::Chung(_) => return Err(khac("TypeError: Object of type date is not JSON serializable")),
    })
}

/// `ra_soat.dong_ra_json(dong)`: bỏ `_row`, tập ô vàng thành danh sách đã sắp, ngày thành {"ngay": "YYYY-MM-DD"}.
fn dong_ra_json(r: &gia::Tu) -> Kq<J> {
    let mut t = Tu::default();
    for (k, v) in &r.0 {
        if k == "_row" {
            continue;
        }
        let v = match (k.as_ref(), v.that()) {
            ("_yellow", V::Ds(d)) => {
                let mut s: Vec<String> = d
                    .iter()
                    .map(|x| x.chu().map(str::to_string).ok_or_else(|| khac("ô vàng không phải chữ")))
                    .collect::<Kq<_>>()?;
                s.sort();
                s.dedup();
                J::from(s)
            }
            (_, V::Ngay(n)) => {
                let mut d = Tu::default();
                d.dat("ngay", format!("{:04}-{:02}-{:02}", n.nam, n.thang, n.ngay));
                J::Tu(d)
            }
            (_, v) => v_json(v)?,
        };
        t.0.push((k.to_string(), v));
    }
    Ok(J::Tu(t))
}

/// `tho.doi_bang(truoc, sau, thay)`: {tên bảng: {them: [dòng json], sua: [{truoc, sau}]}} — chỉ bảng có khác. `thay` (Ép chạy lại):
/// mọi dòng là dòng mới.
pub fn doi_bang(truoc: &[Bang], sau: &[Bang], thay: bool) -> Kq<J> {
    let mut out = Tu::default();
    let rong = Bang {
        ten: String::new(),
        dong: Vec::new(),
    };
    for b in sau {
        let cu = if thay {
            &rong
        } else {
            truoc.iter().find(|x| x.ten == b.ten).unwrap_or(&rong)
        };
        let cho = cu.cho();
        let lay = |i: &str| cho.get(i).and_then(|&n| cu.dong.get(n)).map(|x| &x.1);
        let mut them = Vec::new();
        for (i, d) in &b.dong {
            if !i.is_empty() && lay(i).is_none() {
                them.push(dong_ra_json(d)?);
            }
        }
        let mut sua = Vec::new();
        for (i, d) in &b.dong {
            if let Some(c) = lay(i)
                && khac_nhau(c, d)?
            {
                let mut x = Tu::default();
                x.dat("truoc", dong_ra_json(c)?);
                x.dat("sau", dong_ra_json(d)?);
                sua.push(J::Tu(x));
            }
        }
        if !them.is_empty() || !sua.is_empty() {
            let mut x = Tu::default();
            x.dat("them", J::Ds(them));
            x.dat("sua", J::Ds(sua));
            out.dat(&b.ten, J::Tu(x));
        }
    }
    Ok(J::Tu(out))
}

// ---------------------------------------------------------------- hồ sơ gửi
/// `review.deep_clean`: bỏ ký tự điều khiển ở mọi chuỗi giá trị.
fn sach_sau(v: &J) -> J {
    match v {
        J::Chu(s) => J::Chu(xlsx::o::sach(s)),
        J::Ds(d) => J::Ds(d.iter().map(sach_sau).collect()),
        J::Tu(t) => J::Tu(Tu(t.0.iter().map(|(k, x)| (k.clone(), sach_sau(x))).collect())),
        v => v.clone(),
    }
}

/// `str(nd.get('ma_ho_so') or '').strip()` — `nd` không phải dict: bản Python lỗi AttributeError.
fn ma_ho_so(nd: &J) -> Kq<String> {
    match nd {
        J::Tu(t) => Ok(loi::py::cat(&J::str_hoac(t.lay("ma_ho_so"))).to_string()),
        _ => Err(khac("AttributeError: JSON hồ sơ không phải dict")),
    }
}

/// Mã của các JSON hồ sơ vừa đổi (`doi_json`: đường dẫn tương đối trong thư mục phiên).
pub fn ma_cua_json(dot: &Path, doi_json: &[String]) -> Kq<HashSet<String>> {
    let mut ra = HashSet::new();
    for k in doi_json {
        let f = dot.join(k);
        let b = std::fs::read(&f)?;
        let nd = cau_hinh::json::doc_byte(&b).map_err(|h| khac(format!("JSONDecodeError ({k}: {})", h.0)))?;
        ra.insert(ma_ho_so(&nd)?);
    }
    Ok(ra)
}

/// Phần đọc của `day_len.day_ho_so` (`ho_so.doc_thu_muc_ho_so` + băm PDF + số trang): hồ sơ có mã trong `chi_ma` → {lo: [{ma,
/// ket_qua, tep}], bam_cua: {sha256: file}, bo_qua: ["  bỏ qua — …"]} (bỏ qua: JSON hỏng / thiếu mã / trùng mã của mọi hồ sơ).
pub fn ho_so_de_gui(goc_du_an: &Path, dot: &Path, chi_ma: &HashSet<String>) -> Kq<J> {
    let (mut lo, mut bam_cua, mut bo_qua) = (Vec::new(), Tu::default(), Vec::new());
    let mut da_gap = HashSet::new();
    for jp in cau_hinh::nguon::tim_json_ho_so(dot) {
        let thu_muc = jp.parent().map(tep::ten).unwrap_or_default();
        let ten = tep::ten(&jp);
        let Some(nd) = tep::json(&jp) else {
            bo_qua.push(J::Chu(format!("  bỏ qua — {thu_muc}: không đọc được {ten}")));
            continue;
        };
        let ma = match &nd {
            J::Tu(_) => ma_ho_so(&nd)?,
            _ => String::new(),
        };
        if ma.is_empty() || da_gap.contains(&ma) {
            let vi_sao = if ma.is_empty() {
                "không có mã hồ sơ"
            } else {
                "trùng mã hồ sơ với thư mục khác"
            };
            bo_qua.push(J::Chu(format!("  bỏ qua — {thu_muc}: {ten} {vi_sao}")));
            continue;
        }
        da_gap.insert(ma.clone());
        if !chi_ma.contains(&ma) {
            continue;
        }
        let mut cac_pdf: Vec<PathBuf> = jp
            .parent()
            .map(|p| tep::con(p).unwrap_or_default())
            .unwrap_or_default()
            .into_iter()
            .filter(|p| p.is_file() && tep::duoi(&tep::ten(p)) == ".pdf")
            .collect();
        cac_pdf.sort_by_cached_key(|p| tep::khoa_sap(p));
        let mut cac_tep = Vec::new();
        for f in cac_pdf {
            let sha = py::bam(&f)?;
            bam_cua.dat(&sha, tep::chu(&f));
            let mut t = Tu::default();
            t.dat("ten", tep::ten(&f));
            t.dat("sha256", sha.as_str());
            t.dat("so_trang", pdf::so_trang(goc_du_an, &f));
            cac_tep.push(J::Tu(t));
        }
        let mut m = Tu::default();
        m.dat("ma", ma);
        m.dat("ket_qua", sach_sau(&nd));
        m.dat("tep", J::Ds(cac_tep));
        lo.push(J::Tu(m));
    }
    let mut ra = Tu::default();
    ra.dat("lo", J::Ds(lo));
    ra.dat("bam_cua", J::Tu(bam_cua));
    ra.dat("bo_qua", J::Ds(bo_qua));
    Ok(J::Tu(ra))
}

// ---------------------------------------------------------------- tóm tắt nhật ký
/// `thong_bao.GENERIC_ERROR_MESSAGE`
const LOI_CHUNG: &str = "lỗi chương trình — chụp màn hình gửi quản trị";

/// `tien_trinh.PYTHON_ERROR_RE`: dòng cuối traceback Python ("RuntimeError: …")
static RE_LOI_PY: LazyLock<Option<Regex>> = LazyLock::new(|| Regex::new(r"^[A-Za-z_][\w.]*(?:Error|Exception|Exit)\b").ok());

/// `thong_bao.message_from_log_line(ln)`: câu hiện dưới khung lỗi của trang; dòng "Traceback …" → None.
fn dong_log(ln: &str) -> Option<String> {
    let s = loi::py::cat(ln);
    if s.is_empty() || s.starts_with("Traceback") {
        return None;
    }
    // message_from_text không chắc (hiếm): câu chung như thong_bao.GENERIC_ERROR_MESSAGE — không đưa nguyên dòng log (đường dẫn, mã) lên trang
    let c = loi::ui_core::doc_ban_do::cau_chuoi(s).unwrap_or_else(|_| LOI_CHUNG.to_string());
    Some(if s.starts_with('✗') { format!("✗ {c}") } else { c })
}

/// `may_tho.tom_tat_nhat_ky(log)['dong_loi']`: ≤ 3 dòng lỗi cuối (`tien_trinh.summarize_log`) qua `dong_log`, bỏ trùng giữ thứ tự.
pub fn dong_loi(log: &str) -> Vec<String> {
    let re = RE_LOI_PY.as_ref();
    let loi: Vec<&str> = log
        .split('\n')
        .filter(|ln| {
            let s = loi::py::cat(ln);
            s.starts_with('✗') || ln.contains("Traceback") || s.starts_with("Error") || re.is_some_and(|r| r.is_match(s))
        })
        .map(loi::py::cat)
        .collect();
    let mut ra: Vec<String> = Vec::new();
    for c in loi[loi.len().saturating_sub(3)..].iter().filter_map(|x| dong_log(x)) {
        if !c.is_empty() && !ra.contains(&c) {
            ra.push(c);
        }
    }
    ra
}

#[cfg(test)]
mod tests {
    use super::*;

    fn tu(cac: &[(&'static str, V)]) -> gia::Tu {
        gia::Tu(cac.iter().map(|(k, v)| (std::borrow::Cow::Borrowed(*k), v.clone())).collect())
    }

    fn chu(s: &str) -> V {
        V::Chu(s.to_string())
    }

    fn day_du(them: &[(&'static str, V)]) -> gia::Tu {
        let mut d = tu(&[("_id", chu("A#1")), ("_trang_thai", chu("Chưa kiểm")), ("_ghi_chu_kiem", chu(""))]);
        for (c, _) in COT {
            d.0.push((std::borrow::Cow::Borrowed(c), chu("")));
        }
        for (k, v) in them {
            match d.0.iter_mut().find(|(x, _)| x == k) {
                Some(x) => x.1 = v.clone(),
                None => d.0.push((std::borrow::Cow::Borrowed(*k), v.clone())),
            }
        }
        d
    }

    #[test]
    fn so_dong_nhu_python() {
        let a = day_du(&[("H", chu("A")), ("AA", V::So(100))]);
        // 100 == 100.0, ô trống '' bằng None, thứ tự khóa không tính
        let b = day_du(&[("AA", V::Thuc(100.0)), ("H", chu("A")), ("C", V::Rong)]);
        assert!(!khac_nhau(&a, &b).unwrap_or(true));
        // ghi chú None == ''
        let c = day_du(&[("H", chu("A")), ("AA", V::So(100)), ("_ghi_chu_kiem", V::Rong)]);
        assert!(!khac_nhau(&a, &c).unwrap_or(true));
        // số khác chữ: 100 != '100'
        let d = day_du(&[("H", chu("A")), ("AA", chu("100"))]);
        assert!(khac_nhau(&a, &d).unwrap_or(false));
        // ngày khác chữ ISO
        let n = loi::ngay::Ngay {
            nam: 2020,
            thang: 1,
            ngay: 2,
        };
        assert!(khac_nhau(&day_du(&[("D", V::Ngay(n))]), &day_du(&[("D", chu("2020-01-02"))])).unwrap_or(false));
        // ô vàng: tập, không kể thứ tự
        let v1 = day_du(&[("_yellow", V::Ds(vec![chu("H"), chu("C")]))]);
        let v2 = day_du(&[("_yellow", V::Ds(vec![chu("C"), chu("H")]))]);
        assert!(!khac_nhau(&v1, &v2).unwrap_or(true));
        // bảng thiếu cột: _khong_cot
        let mut thieu = day_du(&[]);
        thieu.0.retain(|(k, _)| k != "AZ");
        assert!(khac_nhau(&day_du(&[]), &thieu).unwrap_or(false));
        // phần máy: True → 'True'
        assert!(!khac_nhau(&day_du(&[("_rel", V::Dung(true))]), &day_du(&[("_rel", chu("True"))])).unwrap_or(true));
    }

    #[test]
    fn doi_bang_them_sua_thay() {
        let b = |dong: Vec<(&str, gia::Tu)>| Bang {
            ten: "ra_soat".into(),
            dong: dong.into_iter().map(|(k, d)| (k.to_string(), d)).collect(),
        };
        let truoc = [b(vec![("A#1", day_du(&[]))])];
        let sau = [b(vec![
            ("A#1", day_du(&[("_trang_thai", chu("Loại bỏ")), ("_row", V::So(2))])),
            ("", day_du(&[("_id", V::Rong)])),
            (
                "A#2",
                day_du(&[("_id", chu("A#2")), ("_yellow", V::Ds(vec![chu("H"), chu("C"), chu("H")]))]),
            ),
        ])];
        let j = doi_bang(&truoc, &sau, false).unwrap_or_default();
        let r = j.lay("ra_soat").cloned().unwrap_or_default();
        assert_eq!(r.lay("them").and_then(J::ds).map(<[J]>::len), Some(1));
        let them = &r.lay("them").and_then(J::ds).unwrap_or_default()[0];
        assert_eq!(them.lay("_yellow"), Some(&J::from(vec!["C".to_string(), "H".to_string()])));
        let sua = r.lay("sua").and_then(J::ds).unwrap_or_default();
        assert_eq!(sua.len(), 1);
        assert_eq!(sua[0].lay("sau").and_then(|x| x.lay("_row")), None);
        assert_eq!(
            sua[0].lay("sau").and_then(|x| x.lay("_trang_thai")).map(J::str),
            Some("Loại bỏ".into())
        );
        // Ép chạy lại: mọi dòng có ID là dòng mới
        let j = doi_bang(&truoc, &sau, true).unwrap_or_default();
        let r = j.lay("ra_soat").cloned().unwrap_or_default();
        assert_eq!(r.lay("them").and_then(J::ds).map(<[J]>::len), Some(2));
        assert_eq!(r.lay("sua").and_then(J::ds).map(<[J]>::len), Some(0));
        // không khác → không có bảng
        assert_eq!(doi_bang(&truoc, &truoc, false).ok(), Some(J::Tu(Tu::default())));
    }

    #[test]
    fn dong_loi_ba_dong_cuoi() {
        // kết quả của bản Python (may_tho.tom_tat_nhat_ky(log)['dong_loi'])
        let log = "   • a\n✗ Không mở được MicroStation\nTraceback (most recent call last):\nRuntimeError: COM\n";
        assert_eq!(
            dong_loi(log),
            vec!["✗ Không mở được MicroStation".to_string(), LOI_CHUNG.to_string()]
        );
        assert_eq!(dong_loi(""), Vec::<String>::new());
        let log = "✗ A lỗi\n✗ B lỗi\r\n  ✗ B lỗi  \nError: hỏng ổ đĩa\n";
        assert_eq!(dong_loi(log), vec!["✗ B lỗi".to_string(), "Error: hỏng ổ đĩa".to_string()]);
        let log = "✗ Lỗi 1 x\n✗ Lỗi 2 y\n✗ Lỗi 3: chạy python -X utf8 scripts/4_ocr_processor.py --dot a lại\n[Errno 2] No such file\n\
                   PermissionError: [Errno 13] không ghi được file\n✅ HOÀN THÀNH\n";
        assert_eq!(
            dong_loi(log),
            vec![
                "✗ Lỗi 2 y".to_string(),
                "✗ Lỗi 3: nhờ quản trị xử lý lại".to_string(),
                "không ghi được file".to_string()
            ]
        );
    }
}
