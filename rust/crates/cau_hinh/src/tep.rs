//! File và đường dẫn như pathlib: ghi nguyên tử, sắp thứ tự, duyệt cây, dạng chuẩn của đường dẫn, giờ máy.

use std::collections::HashMap;
use std::fs;
use std::io;
use std::path::{Component, MAIN_SEPARATOR, Path, PathBuf};
use std::time::{Duration, SystemTime, UNIX_EPOCH};

use chrono::{DateTime, Local};
use loi::py;

use crate::json::{self, J};
use crate::loi::{Kq, Loi, tep};

/// `Path(s)`: bỏ ".", gộp dấu phân cách, "/" → "\" (Windows); rỗng → ".".
pub fn path(s: &str) -> PathBuf {
    let p: PathBuf = Path::new(s).components().filter(|c| *c != Component::CurDir).collect();
    if p.as_os_str().is_empty() { PathBuf::from(".") } else { p }
}

/// `str(p)`
pub fn chu(p: &Path) -> String {
    p.to_string_lossy().into_owned()
}

/// `p.name`
pub fn ten(p: &Path) -> String {
    p.file_name().map(|x| x.to_string_lossy().into_owned()).unwrap_or_default()
}

/// `Path(ten).stem` của một tên file (không có dấu đường dẫn)
pub fn than(ten: &str) -> &str {
    match ten.rfind('.') {
        Some(i) if i > 0 && i + 1 < ten.len() => ten.get(..i).unwrap_or(ten),
        _ => ten,
    }
}

/// `Path(ten).suffix.lower()` của một tên file
pub fn duoi(ten: &str) -> String {
    ten.get(than(ten).len()..).unwrap_or_default().to_lowercase()
}

/// `p.resolve()`: đường dẫn thật, không có dạng "\\?\".
pub fn that(p: &Path) -> PathBuf {
    let Ok(t) = fs::canonicalize(p) else {
        return std::path::absolute(p).unwrap_or_else(|_| p.to_path_buf());
    };
    let s = t.to_string_lossy();
    match (s.strip_prefix(r"\\?\UNC\"), s.strip_prefix(r"\\?\")) {
        (Some(x), _) => PathBuf::from(format!(r"\\{x}")),
        (_, Some(x)) => PathBuf::from(x),
        _ => t.clone(),
    }
}

/// Khóa `sorted()` của Path: từng phần, Windows không phân biệt hoa thường.
pub fn khoa_sap(p: &Path) -> Vec<String> {
    let s = chu(p);
    let s = if cfg!(windows) { s.to_lowercase() } else { s };
    s.split(MAIN_SEPARATOR).map(str::to_string).collect()
}

/// `list(p.iterdir())`
pub fn con(p: &Path) -> io::Result<Vec<PathBuf>> {
    fs::read_dir(p)?.map(|x| x.map(|x| x.path())).collect()
}

/// `sorted(p.iterdir())`
pub fn con_xep(p: &Path) -> io::Result<Vec<PathBuf>> {
    let mut ds = con(p)?;
    ds.sort_by_cached_key(|x| khoa_sap(x));
    Ok(ds)
}

/// `list(p.rglob('*'))`: cả thư mục; không vào thư mục là liên kết; chỗ không đọc được thì bỏ.
pub fn cay(p: &Path) -> Vec<PathBuf> {
    let mut ra = Vec::new();
    for x in con(p).unwrap_or_default() {
        let vao = fs::symlink_metadata(&x).is_ok_and(|m| m.is_dir());
        ra.push(x.clone());
        if vao {
            ra.extend(cay(&x));
        }
    }
    ra
}

/// `p.relative_to(goc).as_posix()`
pub fn tuong_doi(p: &Path, goc: &Path) -> String {
    let r = p.strip_prefix(goc).unwrap_or(p);
    let cac: Vec<String> = r.components().map(|c| c.as_os_str().to_string_lossy().into_owned()).collect();
    cac.join("/")
}

/// Tên khớp glob `*<duoi>`: Windows không phân biệt hoa thường.
pub fn co_duoi(ten: &str, duoi: &str) -> bool {
    if cfg!(windows) {
        ten.to_lowercase().ends_with(duoi)
    } else {
        ten.ends_with(duoi)
    }
}

/// `read_text(encoding='utf-8')` rồi json.loads: lỗi đọc, không UTF-8, JSON hỏng → None.
pub fn json(p: &Path) -> Option<J> {
    json::doc_byte(&fs::read(p).ok()?).ok()
}

/// Nội dung dict để sửa rồi ghi lại (config.doc_json_de_sua): chưa có file → {}; hỏng → JsonHong.
pub fn json_de_sua(p: &Path) -> Kq<json::Tu> {
    let b = match fs::read(p) {
        Ok(b) => b,
        Err(e) if e.kind() == io::ErrorKind::NotFound => return Ok(json::Tu::default()),
        Err(e) => return Err(Loi::Tep(p.to_path_buf(), e)),
    };
    let s = std::str::from_utf8(&b).map_err(|_| Loi::Khac("UnicodeDecodeError", "file không phải UTF-8".to_string()))?;
    match json::doc(s) {
        Ok(J::Tu(t)) => Ok(t),
        _ => {
            let ten = ten(p);
            Err(Loi::JsonHong(format!(
                "File {ten} của địa bàn bị hỏng (không đọc được nội dung) — chưa lưu gì để khỏi ghi đè các khai báo khác trong file. Mở \
                 {ten} sửa lại cho đúng, hoặc đổi tên file đó rồi khai lại."
            )))
        }
    }
}

/// Chữ ghi ở chế độ văn bản của Python: "\n" thành dấu xuống dòng của hệ điều hành.
pub fn chu_tep(s: &str) -> String {
    if cfg!(windows) { s.replace('\n', "\r\n") } else { s.to_string() }
}

/// `write_text` qua file tạm rồi thay thế: người đọc luôn thấy bản cũ hoặc bản mới (config.ghi_json, 4_ocr_processor.ghi_json).
pub fn ghi_chu(p: &Path, s: &str) -> Kq<()> {
    ghi_byte(p, chu_tep(s).as_bytes())
}

pub fn ghi_byte(p: &Path, b: &[u8]) -> Kq<()> {
    if let Some(cha) = p.parent() {
        fs::create_dir_all(cha).map_err(tep(cha))?;
    }
    let luc = SystemTime::now().duration_since(UNIX_EPOCH).map_or(0, |d| d.as_nanos());
    let tam = p.with_file_name(format!("{}.{}_{luc}.tmp", ten(p), std::process::id()));
    let mut kq = fs::write(&tam, b);
    for lan in 0..20 {
        if kq.is_err() {
            break;
        }
        kq = fs::rename(&tam, p);
        match &kq {
            // Windows: đích đang có người mở đọc (5, 32)
            Err(e) if lan < 19 && (e.kind() == io::ErrorKind::PermissionDenied || cfg!(windows) && e.raw_os_error() == Some(32)) => {
                std::thread::sleep(Duration::from_millis(50));
                kq = Ok(());
            }
            _ => break,
        }
    }
    if kq.is_err() {
        let _ = fs::remove_file(&tam);
    }
    kq.map_err(tep(p))
}

/// `config.ghi_json` (indent 1; bo_ban_do.json indent 2), `4_ocr_processor.ghi_json` (indent 1).
pub fn ghi_json(p: &Path, v: &J, thut: usize) -> Kq<()> {
    ghi_chu(p, &json::ghi(v, Some(thut), false))
}

/// `st_mtime_ns`
pub fn gio_sua_ns(m: &fs::Metadata) -> i128 {
    let t = m.modified().unwrap_or(UNIX_EPOCH);
    match t.duration_since(UNIX_EPOCH) {
        Ok(d) => i128::try_from(d.as_nanos()).unwrap_or(0),
        Err(e) => -i128::try_from(e.duration().as_nanos()).unwrap_or(0),
    }
}

/// Giờ máy của một mốc.
pub fn gio_may(t: SystemTime) -> DateTime<Local> {
    t.into()
}

/// `f'{x / 1e6:.1f} MB'`
pub fn mb(byte: u64) -> String {
    #[allow(clippy::cast_precision_loss)]
    let x = byte as f64 / 1e6;
    format!("{x:.1} MB")
}

/// `sorted(key=lambda r: [x.casefold() for x in r.split('/')])`
pub fn khoa_duong(rel: &str) -> Vec<String> {
    rel.replace('\\', "/").split('/').map(py::casefold).collect()
}

/// dict khóa chuỗi giữ thứ tự chèn, tra nhanh (danh sách vài nghìn mã).
#[derive(Debug, Clone)]
pub struct TuDien<V> {
    ds: Vec<(String, V)>,
    cho: HashMap<String, usize>,
}

impl<V> Default for TuDien<V> {
    fn default() -> Self {
        TuDien {
            ds: Vec::new(),
            cho: HashMap::new(),
        }
    }
}

impl<V> TuDien<V> {
    pub fn lay(&self, k: &str) -> Option<&V> {
        self.cho.get(k).and_then(|&i| self.ds.get(i)).map(|(_, v)| v)
    }

    pub fn sua(&mut self, k: &str) -> Option<&mut V> {
        let i = *self.cho.get(k)?;
        self.ds.get_mut(i).map(|(_, v)| v)
    }

    pub fn dat(&mut self, k: &str, v: V) {
        if let Some(x) = self.sua(k) {
            *x = v;
        } else {
            self.cho.insert(k.to_string(), self.ds.len());
            self.ds.push((k.to_string(), v));
        }
    }

    pub fn cac(&self) -> &[(String, V)] {
        &self.ds
    }

    pub fn khoa(&self) -> Vec<String> {
        self.ds.iter().map(|(k, _)| k.clone()).collect()
    }

    pub fn rong(&self) -> bool {
        self.ds.is_empty()
    }

    pub fn dai(&self) -> usize {
        self.ds.len()
    }
}

impl<V> TuDien<Vec<V>> {
    /// `d.setdefault(k, []).append(v)`
    pub fn them(&mut self, k: &str, v: V) {
        match self.sua(k) {
            Some(x) => x.push(v),
            None => self.dat(k, vec![v]),
        }
    }
}

impl TuDien<usize> {
    /// `Counter[k] += 1`
    pub fn dem(&mut self, k: &str) {
        match self.sua(k) {
            Some(x) => *x += 1,
            None => self.dat(k, 1),
        }
    }
}
