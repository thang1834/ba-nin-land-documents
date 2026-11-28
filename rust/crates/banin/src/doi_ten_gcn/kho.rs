//! Bộ nhớ kết quả đọc mã (`doi_ten_gcn.doc_kho_nho` / `_luu_kho_nho` / `_con_dung` / `_don_vi`) và danh sách PDF của thư mục (`ds_pdf`).
//! Bộ nhớ là JSON `{tên file: mục}` ở `data/_he_thong/doi_ten/<sha1 đường dẫn>[:16].json`; mục giữ nguyên mọi khóa, đúng thứ tự (bản
//! Python đọc lại cùng file). Mục dạng lạ (không phải dict, khóa thường dùng mang kiểu khác) → nhường bản Python.

use std::cmp::Ordering;
use std::fs;
use std::path::{Path, PathBuf};

use cau_hinh::json::{self, J, Tu};
use cau_hinh::tep;
use sha1::{Digest, Sha1};

use crate::nhuong::{Kq, nhuong};

/// `KIEU_DOC`
pub const KIEU_DOC: i64 = 2;

/// Một phần của khóa xếp tên tự nhiên: chữ (thường) hay số (chữ số đã bỏ số 0 đầu).
#[derive(PartialEq, Eq)]
enum Phan {
    Chu(String),
    So(String),
}

impl PartialOrd for Phan {
    fn partial_cmp(&self, o: &Self) -> Option<Ordering> {
        Some(self.cmp(o))
    }
}

impl Ord for Phan {
    fn cmp(&self, o: &Self) -> Ordering {
        match (self, o) {
            (Phan::Chu(a), Phan::Chu(b)) => a.cmp(b),
            (Phan::So(a), Phan::So(b)) => a.len().cmp(&b.len()).then_with(|| a.cmp(b)),
            // `re.split(r'(\d+)')` xen kẽ chữ / số nên hai khóa cùng vị trí luôn cùng loại
            (Phan::Chu(_), Phan::So(_)) => Ordering::Less,
            (Phan::So(_), Phan::Chu(_)) => Ordering::Greater,
        }
    }
}

/// `[int(x) if x.isdigit() else x.lower() for x in re.split(r'(\d+)', ten)]`; None khi tên có chữ số ngoài ASCII (`\d` / `isdigit` của
/// Python nhận cả chữ số Unicode — bản Rust chưa làm).
fn khoa_tu_nhien(ten: &str) -> Option<Vec<Phan>> {
    if ten.chars().any(|c| !c.is_ascii() && c.is_numeric()) {
        return None;
    }
    let mut ra = Vec::new();
    let mut chu = String::new();
    let mut so = String::new();
    for c in ten.chars() {
        if c.is_ascii_digit() {
            if so.is_empty() {
                ra.push(Phan::Chu(std::mem::take(&mut chu).to_lowercase()));
            }
            so.push(c);
        } else {
            if !so.is_empty() {
                let t = so.trim_start_matches('0');
                ra.push(Phan::So(t.to_string()));
                so.clear();
            }
            chu.push(c);
        }
    }
    if so.is_empty() {
        ra.push(Phan::Chu(chu.to_lowercase()));
    } else {
        ra.push(Phan::So(so.trim_start_matches('0').to_string()));
        ra.push(Phan::Chu(String::new()));
    }
    Some(ra)
}

/// Tên file (UTF-8); tên không đọc được thành chuỗi → nhường.
pub fn ten_cua(p: &Path) -> Kq<String> {
    match p.file_name().and_then(|t| t.to_str()) {
        Some(t) => Ok(t.to_string()),
        None => nhuong("tên file không phải UTF-8"),
    }
}

/// `ds_pdf`: PDF nằm ngay trong thư mục (không vào thư mục con), xếp tên tự nhiên — bằng nhau giữ thứ tự `iterdir`.
pub fn ds_pdf(thu_muc: &Path) -> Kq<Vec<PathBuf>> {
    let Ok(rd) = fs::read_dir(thu_muc) else {
        return nhuong("không đọc được thư mục");
    };
    let mut ds = Vec::new();
    for e in rd {
        let Ok(e) = e else {
            return nhuong("không đọc được thư mục");
        };
        let p = e.path();
        let ten = ten_cua(&p)?;
        // Path.suffix: phần sau dấu chấm cuối, tên bắt đầu bằng dấu chấm không tính
        let duoi = ten.rfind('.').filter(|i| *i > 0).map(|i| &ten[i..]);
        if p.is_file() && duoi.is_some_and(|d| d.to_lowercase() == ".pdf") {
            let Some(k) = khoa_tu_nhien(&ten) else {
                return nhuong("tên file có chữ số ngoài ASCII");
            };
            ds.push((k, p));
        }
    }
    ds.sort_by(|a, b| a.0.cmp(&b.0));
    Ok(ds.into_iter().map(|(_, p)| p).collect())
}

/// `tep_kho_nho`: `thu_muc` là đường dẫn đã `resolve()` (nơi gọi kiểm).
pub fn tep_kho_nho(he_thong: &Path, thu_muc: &str) -> PathBuf {
    let thuong = thu_muc.replace('/', "\\").to_lowercase();
    let bam = Sha1::digest(thuong.as_bytes());
    let hex: String = bam.iter().map(|b| format!("{b:02x}")).collect();
    he_thong.join("doi_ten").join(format!("{}.json", &hex[..16]))
}

/// Kiểu của một khóa trong mục bộ nhớ có đúng như bản Python ghi không (vắng / None luôn được).
fn kiem_khoa(m: &Tu, gcn: bool) -> bool {
    let chu_hay_rong = |k: &str| matches!(m.lay(k), None | Some(J::Rong | J::Chu(_)));
    let so_hay_rong = |k: &str| matches!(m.lay(k), None | Some(J::Rong | J::Nguyen(_) | J::Thuc(_)));
    let nguyen_hay_rong = |k: &str| matches!(m.lay(k), None | Some(J::Rong | J::Nguyen(_)));
    let phieu = match m.lay("phieu") {
        None | Some(J::Rong) => true,
        Some(J::Tu(t)) => t.0.iter().all(|(_, p)| {
            p.tu().is_some_and(|p| {
                matches!(p.lay("phieu"), None | Some(J::Rong | J::Nguyen(_)))
                    && matches!(p.lay("diem"), None | Some(J::Rong | J::Nguyen(_) | J::Thuc(_)))
            })
        }),
        Some(_) => false,
    };
    let cac_trang = match m.lay("cac_trang") {
        None | Some(J::Rong) => true,
        Some(J::Ds(d)) => d.iter().all(|x| matches!(x, J::Nguyen(_))),
        Some(_) => false,
    };
    // giay_thuc có mà là None: bản Python cộng None → TypeError
    let giay_thuc = matches!(m.lay("giay_thuc"), None | Some(J::Nguyen(_) | J::Thuc(_)));
    let co_ban = ["ma", "chot", "llm", "ly_do", "anh", "luc", "da_tach"]
        .into_iter()
        .all(chu_hay_rong)
        && ["giay", "giay_llm"].into_iter().all(so_hay_rong)
        && ["trang", "so_trang"].into_iter().all(nguyen_hay_rong)
        && phieu
        && cac_trang
        && giay_thuc;
    let ds_gcn = match m.lay("gcn") {
        None | Some(J::Rong) => true,
        Some(J::Ds(d)) if !gcn => d.iter().all(|g| g.tu().is_some_and(|g| kiem_khoa(g, true))),
        Some(_) => false,
    };
    // mã ra mà toàn khoảng trắng: bản Python `m.split()[0]` → IndexError
    let ma_sach = ["ma", "chot"].into_iter().all(|k| {
        m.lay(k)
            .and_then(J::chu)
            .is_none_or(|s| s.is_empty() || !loi::py::cat(s).is_empty())
    });
    co_ban && ds_gcn && ma_sach
}

/// `doc_kho_nho`: {tên file: mục}; chưa có / file hỏng → rỗng. Mục dạng lạ → nhường.
pub fn doc_kho_nho(f: &Path) -> Kq<Tu> {
    let Ok(b) = fs::read(f) else {
        return Ok(Tu::default());
    };
    let Ok(chu) = String::from_utf8(b) else {
        return Ok(Tu::default());
    };
    // utf-8 có BOM: json.loads(read_text(encoding='utf-8')) báo lỗi → {}
    let Ok(J::Tu(kho)) = json::doc(&chu) else {
        return Ok(Tu::default());
    };
    for (_, m) in &kho.0 {
        if !m.tu().is_some_and(|m| kiem_khoa(m, false)) {
            return nhuong("bộ nhớ đọc mã có mục dạng lạ");
        }
    }
    // khóa trùng trong JSON: dict của Python giữ giá trị sau, ở chỗ của lần đầu
    let mut gon = Tu::default();
    for (k, v) in kho.0 {
        gon.dat(&k, v);
    }
    Ok(gon)
}

/// `_luu_kho_nho`: file tạm `<tên>.<pid>.tmp` rồi thay.
pub fn luu_kho_nho(f: &Path, kho: &Tu) -> std::io::Result<()> {
    if let Some(d) = f.parent() {
        fs::create_dir_all(d)?;
    }
    let tam = f.with_file_name(format!("{}.{}.tmp", tep::ten(f), std::process::id()));
    fs::write(&tam, json::ghi(&J::Tu(kho.clone()), None, false))?;
    fs::rename(&tam, f)
}

/// `_dau`: [cỡ, mtime_ns].
pub fn dau(p: &Path) -> Option<J> {
    let m = fs::metadata(p).ok()?;
    let ns = i64::try_from(tep::gio_sua_ns(&m)).ok()?;
    let co = i64::try_from(m.len()).ok()?;
    Some(J::Ds(vec![J::Nguyen(co), J::Nguyen(ns)]))
}

/// `a == b` của Python cho số / danh sách số.
fn bang_py(a: &J, b: &J) -> bool {
    match (a, b) {
        (J::Ds(x), J::Ds(y)) => x.len() == y.len() && x.iter().zip(y).all(|(p, q)| bang_py(p, q)),
        (J::Nguyen(x), J::Thuc(y)) | (J::Thuc(y), J::Nguyen(x)) => (*x as f64) == *y,
        (J::Dung(x), J::Nguyen(y)) | (J::Nguyen(y), J::Dung(x)) => i64::from(*x) == *y,
        (J::Dung(x), J::Thuc(y)) | (J::Thuc(y), J::Dung(x)) => f64::from(u8::from(*x)) == *y,
        _ => a == b,
    }
}

/// `muc.get(k)` hay None.
pub fn lay<'a>(m: &'a J, k: &str) -> &'a J {
    static RONG: J = J::Rong;
    m.lay(k).unwrap_or(&RONG)
}

/// `_con_dung(p, muc)`: file chưa đổi (cỡ, mtime) và mục đọc theo cách quét mọi trang (kiểu cũ còn dùng khi đã có mã).
pub fn con_dung(p: &Path, muc: Option<&J>) -> bool {
    let Some(m) = muc.filter(|m| m.co()) else {
        return false;
    };
    let Some(d) = dau(p) else {
        return false;
    };
    bang_py(lay(m, "dau"), &d) && (bang_py(lay(m, "kieu"), &J::Nguyen(KIEU_DOC)) || lay(m, "ma").co() || lay(m, "chot").co())
}

/// `_don_vi`: {khóa dòng: mục} — file có từ hai GCN (mục có 'gcn') mỗi GCN một khóa '<tên>|<thứ tự>'.
pub fn don_vi(kho: &Tu) -> Vec<(String, &J)> {
    let mut ra: Vec<(String, &J)> = Vec::new();
    for (ten, m) in &kho.0 {
        match lay(m, "gcn") {
            J::Ds(ds) if !ds.is_empty() => {
                for (k, g) in ds.iter().enumerate() {
                    them_khoa(&mut ra, format!("{ten}|{k}"), g);
                }
            }
            _ => them_khoa(&mut ra, ten.clone(), m),
        }
    }
    ra
}

/// `ra[k] = v` của dict: khóa đã có giữ chỗ.
fn them_khoa<'a>(ra: &mut Vec<(String, &'a J)>, k: String, v: &'a J) {
    match ra.iter_mut().find(|(x, _)| *x == k) {
        Some(x) => x.1 = v,
        None => ra.push((k, v)),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn xep(ten: &[&str]) -> Vec<String> {
        let mut ds: Vec<_> = ten.iter().filter_map(|t| khoa_tu_nhien(t).map(|k| (k, (*t).to_string()))).collect();
        ds.sort_by(|a, b| a.0.cmp(&b.0));
        ds.into_iter().map(|x| x.1).collect()
    }

    #[test]
    fn xep_tu_nhien_nhu_python() {
        assert_eq!(xep(&["10.pdf", "9.pdf", "061.PDF"]), ["9.pdf", "10.pdf", "061.PDF"]);
        assert_eq!(xep(&["b.pdf", "A.pdf", "a1.pdf", "a.pdf"]), ["A.pdf", "a.pdf", "a1.pdf", "b.pdf"]);
        // bằng nhau (07 == 7) giữ thứ tự vào
        assert_eq!(xep(&["07.pdf", "7.pdf"]), ["07.pdf", "7.pdf"]);
        assert!(khoa_tu_nhien("١.pdf").is_none());
    }

    #[test]
    fn tep_kho_nho_nhu_python() {
        // hashlib.sha1(os.path.normcase(r'C:\Quet\Lo 1').encode()).hexdigest()[:16]
        let f = tep_kho_nho(Path::new("H"), r"C:\Quet\Lo 1");
        assert_eq!(f, Path::new("H").join("doi_ten").join("6d6e3ff4c2f6f58c.json"));
    }
}
