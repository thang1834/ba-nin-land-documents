//! Đọc mã bìa GCN cả đường bằng Rust (`crates/ocr` `ma_bia`, phần quyết định `crates/loi` `ma_bia`) — bên Python chọn bản ở
//! scripts/ocr_rust.py (BANIN_MA_RUST): `goi_y_ma.doc_ma`, `goi_y_ma.doc_ma_vung`, nhận loại trang của Đổi tên theo mã GCN. Dùng máy
//! đọc của `ocr_nap`; khóa máy đọc theo từng biến thể (luồng khác chen được giữa hai biến thể, như khóa `toa_do._lock`).
//!
//! `ma_*`: phần sau RapidOCR trên dòng chữ có sẵn (kiểm từng hàm với bản Python bằng pytest, không cần mô hình).

use ::loi::ma_bia::{self as mb, Dong, KqMa};
use ::ocr as o;
use pyo3::prelude::*;
use pyo3::types::{PyDict, PyList, PySequence};

use crate::anh::{may, tinh};
use crate::{KhongChac, loi};

fn anh_vao(rgb: &[u8], w: usize, h: usize) -> PyResult<o::Anh> {
    o::Anh::moi(w, h, rgb.to_vec()).map_err(|_| KhongChac::new_err("ảnh sai cỡ"))
}

/// Đọc một biến thể bằng máy đọc chung, giữ khóa chỉ trong lúc đọc.
fn doc(m: &std::sync::Mutex<o::MayDoc>) -> impl FnMut(&o::Anh) -> Result<Vec<o::DongKhung>, o::Loi> + '_ {
    move |b| m.lock().map_err(|_| o::Loi("máy OCR hỏng".into()))?.khung_dong(b)
}

/// Dict kết quả như `goi_y_ma._quyet_dinh` (+ 'khung' khi `co_khung`, như `doc_ma` trên ảnh thật).
fn dict_ma<'py>(py: Python<'py>, kq: &KqMa, co_khung: bool) -> PyResult<Bound<'py, PyDict>> {
    let d = PyDict::new(py);
    d.set_item("ma", kq.ma.as_deref())?;
    d.set_item("can_kiem", kq.can_kiem)?;
    d.set_item("ung_vien", PyList::new(py, &kq.ung_vien)?)?;
    d.set_item("ly_do", kq.ly_do)?;
    let phieu = PyDict::new(py);
    for (ma, so, diem, sach) in &kq.phieu {
        let p = PyDict::new(py);
        p.set_item("phieu", so)?;
        p.set_item("diem", diem)?;
        p.set_item("sach", sach)?;
        phieu.set_item(ma, p)?;
    }
    d.set_item("phieu", phieu)?;
    if co_khung {
        d.set_item("khung", kq.khung.map(|k| k.to_vec()))?;
    }
    Ok(d)
}

/// `goi_y_ma.doc_ma` trên ảnh RGB (đã mở + xoay EXIF bằng Pillow như `toa_do._image`) → dict như bản Python, có 'khung'. Chưa `ocr_nap`
/// → RuntimeError; ảnh bản Rust không chắc đọc như bản Python, RapidOCR bản Rust lỗi → KhongChac.
#[pyfunction]
fn ocr_doc_ma<'py>(py: Python<'py>, rgb: &[u8], w: usize, h: usize) -> PyResult<Bound<'py, PyDict>> {
    let m = may()?;
    let a = anh_vao(rgb, w, h)?;
    let kq = tinh(py, || o::ma_bia::doc_ma(&a, doc(m)))?.map_err(loi)?;
    dict_ma(py, &kq, true)
}

/// `goi_y_ma.doc_ma_vung` trên ảnh RGB như trang hiện ra, vùng [x0, y0, x1, y1] 0–1 → (mã | None, ≤ 3 ứng viên).
#[pyfunction]
fn ocr_doc_ma_vung(py: Python<'_>, rgb: &[u8], w: usize, h: usize, vung: [f64; 4]) -> PyResult<(Option<String>, Vec<String>)> {
    let m = may()?;
    let a = anh_vao(rgb, w, h)?;
    tinh(py, || o::ma_bia::doc_ma_vung(&a, vung, doc(m)))?.map_err(loi)
}

/// `doi_ten_gcn._loai_trang(toa_do.row_frames(ảnh))` trên ảnh RGB → ('bia' | 'trong' | 'khac', số từ khóa mặt trong).
#[pyfunction]
fn ocr_nhan_trang(py: Python<'_>, rgb: &[u8], w: usize, h: usize) -> PyResult<(&'static str, usize)> {
    let m = may()?;
    let a = anh_vao(rgb, w, h)?;
    tinh(py, || o::ma_bia::nhan_trang(&a, doc(m)))?.map_err(loi)
}

// ---------------------------------------------------------------- phần sau RapidOCR, trên dòng có sẵn

/// Dòng `khung_dong` (danh sách / bộ 6 phần tử, chữ là str) → `Dong`; dạng khác → TypeError.
fn cac_dong(v: &Bound<'_, PyAny>) -> PyResult<Vec<Dong>> {
    let mut ra = Vec::new();
    for d in v.try_iter()? {
        let d = d?;
        let s = d.cast::<PySequence>()?;
        if s.len()? != 6 {
            return Err(KhongChac::new_err("dòng không đủ 6 phần tử"));
        }
        let so = |i: usize| -> PyResult<f64> { s.get_item(i)?.extract() };
        ra.push((s.get_item(0)?.extract()?, so(1)?, so(2)?, so(3)?, so(4)?, so(5)?));
    }
    Ok(ra)
}

/// `goi_y_ma.doc_ma(…, dong={tên: dòng})` (không có 'khung'); `dong_cua`: [(tên biến thể, dòng)] theo thứ tự đọc.
#[pyfunction]
fn ma_tu_dong<'py>(py: Python<'py>, dong_cua: &Bound<'py, PyAny>, co_loi: bool) -> PyResult<Bound<'py, PyDict>> {
    let mut ds: Vec<(String, Vec<Dong>)> = Vec::new();
    for x in dong_cua.try_iter()? {
        let x = x?;
        ds.push((x.get_item(0)?.extract()?, cac_dong(&x.get_item(1)?)?));
    }
    let mut phieu = Vec::new();
    for (ten, d) in &ds {
        phieu.push((ten.clone(), mb::phieu_cua_bien_the(d).map_err(loi)?));
    }
    let cac: Vec<&[Dong]> = ds.iter().map(|x| x.1.as_slice()).collect();
    dict_ma(py, &mb::quyet_dinh(&phieu, co_loi, &cac), false)
}

/// `goi_y_ma._khung_cua_ma`
#[pyfunction]
fn ma_khung(ma: &str, dong_cua: &Bound<'_, PyAny>) -> PyResult<Option<Vec<f64>>> {
    let mut ds: Vec<(String, Vec<Dong>)> = Vec::new();
    for x in dong_cua.try_iter()? {
        let x = x?;
        ds.push((x.get_item(0)?.extract()?, cac_dong(&x.get_item(1)?)?));
    }
    Ok(mb::khung_cua_ma(ma, &ds).map_err(loi)?.map(|k| k.to_vec()))
}

/// `goi_y_ma.doc_ma_vung(…, dong=…)`: dòng của từng biến thể cửa sổ, vùng khoanh gốc → (mã | None, ≤ 3 ứng viên).
#[pyfunction]
fn ma_vung(cac: &Bound<'_, PyAny>, vung: [f64; 4]) -> PyResult<(Option<String>, Vec<String>)> {
    let mut ds = Vec::new();
    for d in cac.try_iter()? {
        ds.push(cac_dong(&d?)?);
    }
    mb::chon_ma_vung(&ds, mb::cua_so_vung(vung).1).map_err(loi)
}

/// `doi_ten_gcn._loai_trang`
#[pyfunction]
fn ma_loai_trang(dong: &Bound<'_, PyAny>) -> PyResult<(&'static str, usize)> {
    mb::loai_trang(&cac_dong(dong)?).map_err(loi)
}

pub fn dang_ky(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(ocr_doc_ma, m)?)?;
    m.add_function(wrap_pyfunction!(ocr_doc_ma_vung, m)?)?;
    m.add_function(wrap_pyfunction!(ocr_nhan_trang, m)?)?;
    m.add_function(wrap_pyfunction!(ma_tu_dong, m)?)?;
    m.add_function(wrap_pyfunction!(ma_khung, m)?)?;
    m.add_function(wrap_pyfunction!(ma_vung, m)?)?;
    m.add_function(wrap_pyfunction!(ma_loai_trang, m)?)?;
    Ok(())
}
