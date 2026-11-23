//! Tên sheet ↔ thôn / TDP (khoa_tdp, khop_sheet_tdp, ten_sheet).

use loi::chu::{chuan_tdp, tdp_tu_ten_file};
use loi::{Kq, Loi, py};

use crate::{SHEET_PHU, SHEET_TONG};

/// `Path(ten).name` khi tên có "/" (POSIX và Windows giống nhau, trừ tên mở đầu "//"); "\\", ":" thì tùy hệ điều hành → nhường.
fn ten_cuoi(ten: &str) -> Kq<&str> {
    if ten.contains(['\\', ':', '\0']) || ten.starts_with("//") {
        return Err(Loi::KhongChac("tên có dấu đường dẫn"));
    }
    if ten == "." {
        return Ok("");
    }
    if !ten.contains('/') {
        return Ok(ten);
    }
    Ok(ten.split('/').rfind(|p| !p.is_empty() && *p != ".").unwrap_or(""))
}

/// `khoa_tdp`: khóa ghép tên sheet ↔ thôn / TDP
pub fn khoa_tdp(ten: &str) -> Kq<String> {
    let tdp = tdp_tu_ten_file(ten_cuoi(ten)?)?;
    Ok(chuan_tdp(if tdp.is_empty() { ten } else { &tdp }))
}

/// {khóa thôn: tên sheet} theo thứ tự sheet
pub type Khop = Vec<(String, String)>;

/// `khop_sheet_tdp` → ({khóa thôn: tên sheet}, cảnh báo)
pub fn khop_sheet_tdp<S: AsRef<str>>(ten_sheet: &[S]) -> Kq<(Khop, Vec<String>)> {
    let mut khop: Khop = Vec::new();
    let mut canh_bao = Vec::new();
    let khong_thon: Vec<String> = std::iter::once(SHEET_TONG).chain(SHEET_PHU).map(chuan_tdp).collect();
    for ten in ten_sheet.iter().map(AsRef::as_ref) {
        if khong_thon.contains(&chuan_tdp(ten)) {
            continue;
        }
        let k = khoa_tdp(ten)?;
        if k.is_empty() {
            continue;
        }
        if let Some((_, truoc)) = khop.iter().find(|(x, _)| *x == k) {
            canh_bao.push(format!("sheet \"{ten}\" trùng thôn / TDP với sheet \"{truoc}\" — bỏ qua"));
            continue;
        }
        khop.push((k, ten.to_string()));
    }
    Ok((khop, canh_bao))
}

/// `ten_sheet`: tên sheet Excel hợp lệ từ tên thôn (≤ 31 ký tự, không []:*?/\)
pub fn ten_sheet(ten: &str) -> String {
    let s: String = ten.chars().map(|c| if "[]:*?/\\".contains(c) { ' ' } else { c }).collect();
    py::cac_tu(&s).collect::<Vec<_>>().join(" ").chars().take(31).collect()
}
