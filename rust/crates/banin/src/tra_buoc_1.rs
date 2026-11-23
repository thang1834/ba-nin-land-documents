//! Mã loại đất của (tờ, thửa) trong danh sách phân loại Bước 1 của địa bàn: `thong_bao_kq.loai_dat_buoc_1` — phiên Bước 1 mới nhất của
//! mỗi TDP (`ui/core/paths.list_tdp(ca_chua_gan=True)`), đọc như `ui/core/ban_do.nap_gd1` (pandas `header=1`), gộp như
//! `gop_gd1_theo_tdp` không chọn TDP (bản gặp trước thắng).
//!
//! Chỉ phần thông báo cần: khóa `Mã tờ-thửa` → `Mã loại đất`. Chỗ pandas đọc khác chữ của ô (chữ trông như số / đúng sai bị đổi kiểu,
//! ô số âm / thập phân, ô ngày, ô đúng sai), sheet một dòng (pandas báo lỗi, bản Python khi đó bỏ cả danh sách), file / thư mục đọc không được → `Err(lý do)`: người
//! gọi nhường bản Python.

use std::cmp::Ordering;
use std::collections::HashMap;
use std::fs;
use std::path::{Path, PathBuf};
use std::time::UNIX_EPOCH;

use cau_hinh::bang_tinh::{self, O, Sheet};
use cau_hinh::duong_dan::{CuaDiaBan, PHAN_LOAI_FILE, Phien, thu_muc_dot};
use cau_hinh::json::{self, J};
use loi::chu::{chuan_tdp, tdp_tu_ten_file};
use loi::py;

pub type Kq<T> = Result<T, &'static str>;

/// ban_do.GD1_SHEETS
const SHEET: [&str; 6] = [
    "Đất ở - Có chủ",
    "Đất ở - Chưa có chủ",
    "NN - Có chủ",
    "NN - Chưa có chủ",
    "Đất UBND",
    "Đất khác",
];
/// ban_do.GD1_RA_SOAT_SHEET: nap_gd1 cũng đọc (chỉ lấy lý do rà soát) nên sheet này lỗi thì bản Python cũng bỏ cả danh sách
const SHEET_RA_SOAT: &str = "Cần rà soát";
const COT_KHOA: &str = "Mã tờ-thửa";
const COT_LOAI: &str = "Mã loại đất";
/// pandas `STR_NA_VALUES` (pandas 3.0): ô chữ đúng như vậy thành NaN
const NA: [&str; 19] = [
    "", "#N/A", "#N/A N/A", "#NA", "-1.#IND", "-1.#QNAN", "-NaN", "-nan", "1.#IND", "1.#QNAN", "<NA>", "N/A", "NA", "NULL", "NaN", "None",
    "n/a", "nan", "null",
];

/// `stat().st_mtime` (số thực như CPython: giây + nano giây × 1e-9)
#[allow(clippy::cast_precision_loss)]
fn gio_sua(p: &Path) -> Kq<f64> {
    let t = fs::metadata(p)
        .and_then(|m| m.modified())
        .map_err(|_| "không đọc được giờ sửa thư mục / file Bước 1")?;
    let d = t.duration_since(UNIX_EPOCH).map_err(|_| "giờ sửa trước 1970")?;
    Ok(d.as_secs() as f64 + f64::from(d.subsec_nanos()) * 1e-9)
}

/// `bool(v)` của giá trị JSON
fn co(v: &J) -> bool {
    match v {
        J::Rong => false,
        J::Dung(b) => *b,
        J::Nguyen(n) => *n != 0,
        J::Lon(_) => true,
        J::Thuc(x) => *x != 0.0,
        J::Chu(s) => !s.is_empty(),
        J::Ds(d) => !d.is_empty(),
        J::Tu(t) => !t.0.is_empty(),
    }
}

/// `paths.tdp_cua_dot(td)[0]` (chưa chuẩn hóa — người gọi lấy `chuan_tdp`)
fn tdp_cua_dot(td: &Phien) -> Kq<String> {
    let Ok(b) = fs::read(td.phan_loai.join("phan_loai.json")) else {
        return Ok(String::new());
    };
    let Ok(s) = String::from_utf8(b) else { return Ok(String::new()) };
    let Ok(log) = json::doc(&s) else { return Ok(String::new()) };
    let J::Tu(t) = log else {
        return Err("phan_loai.json không phải dict");
    };
    if let Some(v) = t.lay("tdp").filter(|v| co(v)) {
        return match v {
            J::Chu(s) => Ok(s.clone()),
            _ => Err("phan_loai.json: tdp không phải chuỗi"),
        };
    }
    let ten = match t.lay("doc_file").filter(|v| co(v)) {
        None => return Ok(String::new()),
        Some(J::Ds(ds)) => match ds.first() {
            Some(J::Tu(f)) => match f.lay("file") {
                None | Some(J::Rong) => String::new(),
                Some(J::Chu(s)) => s.clone(),
                Some(_) => return Err("phan_loai.json: tên file không phải chuỗi"),
            },
            _ => return Err("phan_loai.json: doc_file lạ"),
        },
        Some(_) => return Err("phan_loai.json: doc_file lạ"),
    };
    tdp_tu_ten_file(&ten).map_err(|_| "tên file TDP lạ")
}

/// Một phiên trong `list_dot`.
struct Dot {
    ten: String,
    tdp: String,
    co_buoc_1: bool,
    moc_gd1: f64,
    gio_thu_muc: f64,
}

/// `[(tdp, duong_dan_gd1(ds[0])) for tdp, ds in paths.list_tdp(ca_chua_gan=True).items()]` → các file theo thứ tự.
fn cac_tep(dot_dir: &Path) -> Kq<Vec<PathBuf>> {
    if !dot_dir.exists() {
        return Ok(Vec::new());
    }
    let mut ds = Vec::new();
    // thứ tự của iterdir (read_dir) giữ cho chỗ hai khóa sắp bằng nhau
    for x in fs::read_dir(dot_dir).map_err(|_| "không đọc được thư mục dot/")? {
        let p = x.map_err(|_| "không đọc được thư mục dot/")?.path();
        if !p.is_dir() {
            continue;
        }
        let ten = p
            .file_name()
            .and_then(|t| t.to_str())
            .ok_or("tên phiên không phải UTF-8")?
            .to_string();
        let td = thu_muc_dot(&ten, dot_dir).map_err(|_| "tên phiên lạ")?;
        let f = td.phan_loai.join(PHAN_LOAI_FILE);
        let co_buoc_1 = f.exists();
        ds.push(Dot {
            tdp: tdp_cua_dot(&td)?,
            moc_gd1: if co_buoc_1 { gio_sua(&f)? } else { 0.0 },
            gio_thu_muc: gio_sua(&p)?,
            co_buoc_1,
            ten,
        });
    }
    // sorted(..., reverse=True) ổn định: list_dot theo giờ thư mục, rồi list_tdp theo giờ chạy Bước 1
    let giam = |a: f64, b: f64| b.partial_cmp(&a).unwrap_or(Ordering::Equal);
    ds.sort_by(|a, b| giam(a.gio_thu_muc, b.gio_thu_muc));
    ds.sort_by(|a, b| giam(a.moc_gd1, b.moc_gd1));
    let mut da: Vec<String> = Vec::new();
    let mut ra = Vec::new();
    for d in ds.iter().filter(|d| d.co_buoc_1) {
        let k = chuan_tdp(&d.tdp);
        if !da.contains(&k) {
            da.push(k);
            ra.push(
                thu_muc_dot(&d.ten, dot_dir)
                    .map_err(|_| "tên phiên lạ")?
                    .phan_loai
                    .join(PHAN_LOAI_FILE),
            );
        }
    }
    Ok(ra)
}

/// Số nguyên mà float64 của pandas còn in đúng (`str(float(n))` = `n.0`).
const SO_NGUYEN_CHAC: i64 = 1_000_000_000_000_000;

/// Chữ pandas có thể đổi sang số / đúng sai khi cả cột như vậy.
fn doi_kieu(s: &str) -> bool {
    let t = py::cat(s);
    t.parse::<f64>().is_ok() || ["true", "false"].iter().any(|x| t.eq_ignore_ascii_case(x))
}

/// `2_gcn_tracker.chuan_so(r.get(cot))` của một ô đọc qua pandas.
fn chuan_so(o: Option<&O>) -> Kq<String> {
    match o {
        None => Ok(String::new()),
        Some(O::Chu(s)) if NA.contains(&s.as_str()) => Ok(String::new()),
        Some(O::Chu(s)) if doi_kieu(s) => Err("ô Bước 1 dạng số"),
        Some(O::Chu(s)) => {
            let t = py::cat(s);
            let t = t.strip_suffix(".0").filter(|x| py::isdigit(x)).unwrap_or(t);
            Ok(py::nfc(t).into_owned())
        }
        // số nguyên không âm: cột lẫn chữ (object) giữ int, cột toàn số (float64) thành n.0 — chuan_so đều ra str(n)
        Some(O::Nguyen(n)) if (0..SO_NGUYEN_CHAC).contains(n) => Ok(n.to_string()),
        #[allow(clippy::cast_possible_truncation)]
        Some(O::Thuc(x)) if x.fract() == 0.0 && (0.0..1e15).contains(x) => Ok((*x as i64).to_string()),
        Some(_) => Err("ô Bước 1 không phải chữ / số nguyên không âm"),
    }
}

/// Cột đầu tiên có tên `ten` ở dòng tên cột (dòng 2).
fn cot(sh: &Sheet, ten: &str) -> Option<u32> {
    let (_, cac) = sh.cac_hang().iter().find(|h| h.0 == 2)?;
    cac.iter().find(|(_, o)| matches!(o, O::Chu(s) if s == ten)).map(|x| x.0)
}

/// `nap_gd1(path)` phần khóa → mã loại đất, thêm vào `ra` (khóa đã có giữ bản trước).
fn doc_tep(f: &Path, ra: &mut HashMap<String, String>) -> Kq<()> {
    let mut so = bang_tinh::mo(f).map_err(|_| "không mở được danh sách phân loại Bước 1")?;
    let co = so.ten_sheet();
    for ten in SHEET.iter().chain([&SHEET_RA_SOAT]) {
        if !co.iter().any(|x| x == ten) {
            continue;
        }
        let sh = so.sheet(ten).map_err(|_| "không đọc được sheet Bước 1")?;
        match sh.pham_vi().0 {
            0 => continue,
            1 => return Err("sheet Bước 1 chỉ có một dòng"),
            _ => {}
        }
        if *ten == SHEET_RA_SOAT {
            continue;
        }
        let (Some(c_khoa), c_loai) = (cot(&sh, COT_KHOA), cot(&sh, COT_LOAI)) else {
            continue;
        };
        for (r, _) in sh.cac_hang().iter().filter(|h| h.0 > 2) {
            let khoa = chuan_so(sh.o(*r, c_khoa))?;
            if khoa.is_empty() || ra.contains_key(&khoa) {
                continue;
            }
            let loai = match c_loai {
                Some(c) => chuan_so(sh.o(*r, c))?,
                None => String::new(),
            };
            ra.insert(khoa, loai);
        }
    }
    Ok(())
}

/// Bảng `Mã tờ-thửa` → `Mã loại đất` của địa bàn (rỗng khi chưa có phiên Bước 1 nào).
pub fn doc(dd: &CuaDiaBan) -> Kq<HashMap<String, String>> {
    let mut ra = HashMap::new();
    for f in cac_tep(&dd.dot)? {
        doc_tep(&f, &mut ra)?;
    }
    Ok(ra)
}
