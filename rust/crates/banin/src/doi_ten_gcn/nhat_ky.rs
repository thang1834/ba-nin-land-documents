//! Các file nhật ký Excel trong thư mục: đọc nhật ký đổi tên (`ds_nhat_ky`, `_doc_mot_nhat_ky`, `doc_nhat_ky`) và ghi nhật ký một lượt
//! Đọc mã (`_luu_nhat_ky_doc`) / một lần Đổi tên (`_luu_nhat_ky`) — sổ mới như `openpyxl.Workbook()`: sheet NHAT KY, dòng tiêu đề đậm
//! nền xanh, độ rộng cột, khóa dòng đầu.

use std::path::{Path, PathBuf};

use cau_hinh::Loi;
use cau_hinh::json::{J, Tu};
use chrono::{DateTime, Local};
use xlsx::{Doi, GiaTri, Nen, Phong, So};

use super::kho::ten_cua;
use crate::nhuong::{Kq, nhuong};

pub const TIEN_TO_NHAT_KY: &str = "nhat_ky_doi_ten";
pub const TIEN_TO_NHAT_KY_DOC: &str = "nhat_ky_doc_ma";
pub const SHEET: &str = "NHAT KY";
/// `COT`
pub const COT: [&str; 9] = [
    "Thời điểm",
    "Máy",
    "Tên cũ",
    "Trang",
    "Tên mới",
    "Mã GCN",
    "Nguồn mã",
    "Máy đọc",
    "Kết quả",
];
/// `COT_NHAT_KY_DOC`
pub const COT_DOC: [&str; 10] = [
    "Thời điểm",
    "Máy",
    "Tên file",
    "Trang",
    "Mã máy đọc",
    "Kết quả",
    "Phiếu",
    "Điểm",
    "Model OCR đọc",
    "Giây",
];
const RONG_DOC: [f64; 10] = [20.0, 14.0, 28.0, 10.0, 14.0, 52.0, 8.0, 8.0, 16.0, 8.0];
pub const RONG_DOI: [f64; 9] = [20.0, 14.0, 28.0, 10.0, 28.0, 14.0, 12.0, 52.0, 40.0];

/// `ten_may()` của quy_chu
pub fn ten_may() -> String {
    Some(cau_hinh::ban_giao::ten_may())
        .filter(|t| !t.is_empty())
        .unwrap_or_else(|| "may".to_string())
}

/// `ds_nhat_ky`: file `nhat_ky_doi_ten*.xlsx` trong thư mục, tên mới nhất trước.
fn ds_nhat_ky(thu_muc: &Path) -> Kq<Vec<(String, PathBuf)>> {
    let Ok(rd) = std::fs::read_dir(thu_muc) else {
        return nhuong("không đọc được thư mục");
    };
    let mut ds = Vec::new();
    for e in rd {
        let Ok(e) = e else {
            return nhuong("không đọc được thư mục");
        };
        let p = e.path();
        let ten = ten_cua(&p)?;
        let thuong = ten.to_lowercase();
        let duoi = ten.rfind('.').filter(|i| *i > 0).map(|i| ten[i..].to_lowercase());
        if p.is_file() && duoi.as_deref() == Some(".xlsx") && thuong.starts_with(TIEN_TO_NHAT_KY) {
            ds.push((thuong, ten, p));
        }
    }
    ds.sort_by(|a, b| b.0.cmp(&a.0));
    Ok(ds.into_iter().map(|(_, t, p)| (t, p)).collect())
}

/// `config.nfc(v)` của một ô (str(v) rồi NFC, bỏ khoảng trắng hai đầu; None → '').
fn chu_o(v: &GiaTri) -> Kq<String> {
    Ok(match v {
        GiaTri::Rong => String::new(),
        GiaTri::Chu(s) => loi::chu::nfc(s),
        GiaTri::Nguyen(n) => n.to_string(),
        GiaTri::Thuc(x) => loi::py::repr(*x),
        GiaTri::Dung(b) => if *b { "True" } else { "False" }.to_string(),
        _ => return nhuong("ô nhật ký dạng lạ"),
    })
}

/// `_doc_mot_nhat_ky(f)`: dòng theo COT; file không mở được / không có sheet → None.
fn doc_mot(f: &Path) -> Kq<Option<Vec<Vec<String>>>> {
    let mut so = match cau_hinh::bang_tinh::mo_xlsx(f) {
        Ok(s) => s,
        Err(Loi::Khac("BadZipFile" | "KeyError", _) | Loi::Tep(..)) => return Ok(None),
        Err(_) => return nhuong("sổ nhật ký không mở được như openpyxl"),
    };
    let Some(i) = so.vi_tri(SHEET) else {
        return Ok(None);
    };
    let Ok(hang) = so.dong_ro(i, 1, true) else {
        return nhuong("sổ nhật ký không đọc được như openpyxl");
    };
    let mut it = hang.into_iter();
    let dau = it.next().unwrap_or_default().iter().map(chu_o).collect::<Kq<Vec<_>>>()?;
    let mut ra = Vec::new();
    for r in it {
        if !r.iter().any(|v| !v.trong()) {
            continue;
        }
        let mut dong = Vec::new();
        for c in COT {
            let v = match dau.iter().position(|x| x == c) {
                Some(j) if j < r.len() => chu_o(&r[j])?,
                _ => String::new(),
            };
            dong.push(v);
        }
        ra.push(dong);
    }
    Ok(Some(ra))
}

/// `doc_nhat_ky(thu_muc)`: dòng mọi lần đổi tên (dict theo COT + 'File nhật ký'), mới nhất trước.
pub fn doc_nhat_ky(thu_muc: &Path) -> Kq<Vec<J>> {
    let mut ra = Vec::new();
    for (ten, f) in ds_nhat_ky(thu_muc)? {
        for dong in doc_mot(&f)?.unwrap_or_default().into_iter().rev() {
            let mut t = Tu::default();
            for (c, v) in COT.iter().zip(dong) {
                t.dat(c, v);
            }
            t.dat("File nhật ký", ten.as_str());
            ra.push(J::Tu(t));
        }
    }
    Ok(ra)
}

/// Ô Excel của một giá trị (`ws.append`): chuỗi '=…' là ô chữ (`excel_io.dong_chu`).
fn o(v: &J) -> Kq<GiaTri> {
    Ok(match v {
        J::Rong => GiaTri::Rong,
        J::Dung(b) => GiaTri::Dung(*b),
        J::Nguyen(n) => GiaTri::Nguyen(i128::from(*n)),
        J::Thuc(x) if x.is_finite() => GiaTri::Thuc(*x),
        J::Chu(s) => match GiaTri::chu_thuan(s) {
            Ok(g) => g,
            Err(_) => return nhuong("chữ không ghi được vào ô Excel"),
        },
        _ => return nhuong("giá trị nhật ký dạng lạ"),
    })
}

fn xl<T>(r: xlsx::Kq<T>) -> Kq<T> {
    r.map_err(|e| crate::nhuong::Ngung::Nhuong(format!("xlsx: {e}")))
}

/// Sổ nhật ký mới: tiêu đề `cot`, độ rộng `rong`, các dòng `dong` (giá trị theo cột) → byte xlsx.
pub fn so_nhat_ky(cot: &[&str], rong: &[f64], dong: &[Vec<J>]) -> Kq<Vec<u8>> {
    let mut so = xl(So::moi(SHEET))?;
    let (ws, k) = xl(so.sua(0))?;
    xl(ws.them_dong(k, cot.iter().map(|t| GiaTri::Chu((*t).to_string()))))?;
    let mut tieu_de = Doi::default().phong(Phong {
        dam: true,
        ..Phong::default()
    });
    tieu_de.nen = Some(xlsx::Cua::Moi(Nen {
        mau: "DDEBF7",
        mau_sau: Some("00000000"),
    }));
    for c in (1..).take(cot.len()) {
        xl(ws.doi_kieu(k, 1, c, &tieu_de))?;
    }
    for (c, r) in (1..).zip(rong) {
        ws.rong_cot(c, *r);
    }
    xl(ws.khoa_khung("A2"))?;
    for d in dong {
        let v = d.iter().map(o).collect::<Kq<Vec<_>>>()?;
        xl(ws.them_dong(k, v))?;
    }
    xl(so.xong())
}

/// Tên file `<goc>.xlsx` chưa có trong thư mục (`<goc>_2.xlsx`… khi trùng giây).
pub fn ten_chua_co(thu_muc: &Path, goc: &str) -> String {
    let mut so = 1;
    loop {
        let ten = if so == 1 {
            format!("{goc}.xlsx")
        } else {
            format!("{goc}_{so}.xlsx")
        };
        if !thu_muc.join(&ten).exists() {
            return ten;
        }
        so += 1;
    }
}

/// `_luu_nhat_ky_doc(thu_muc, kho, cac_ten)`: dòng của `nhat_ky_doc` cho các file vừa đọc → tên file nhật ký. Không ghi được → Err.
pub fn luu_nhat_ky_doc(thu_muc: &Path, dong_doc: &[J], cac_ten: &[String], bay_gio: DateTime<Local>) -> Kq<Result<String, ()>> {
    let may = ten_may();
    let luc = bay_gio.format("%Y-%m-%d %H:%M:%S").to_string();
    let mut dong = Vec::new();
    for d in dong_doc {
        let ten = d.lay("Tên file").and_then(J::chu).unwrap_or_default();
        if !cac_ten.iter().any(|t| t == ten) {
            continue;
        }
        let doc_luc = d
            .lay("Đọc lúc")
            .filter(|v| v.co())
            .cloned()
            .unwrap_or_else(|| J::from(luc.as_str()));
        dong.push(
            COT_DOC
                .iter()
                .map(|c| match *c {
                    "Thời điểm" => doc_luc.clone(),
                    "Máy" => J::from(may.as_str()),
                    c => d.lay(c).cloned().unwrap_or_else(|| J::from("")),
                })
                .collect(),
        );
    }
    let b = so_nhat_ky(&COT_DOC, &RONG_DOC, &dong)?;
    let goc = format!("{TIEN_TO_NHAT_KY_DOC}_{}", bay_gio.format("%Y%m%d_%H%M%S"));
    let ten = ten_chua_co(thu_muc, &goc);
    Ok(std::fs::write(thu_muc.join(&ten), b).map(|()| ten).map_err(drop))
}
