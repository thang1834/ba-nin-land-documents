//! Báo cáo Bước 5 (crates/bao_cao_5) cho scripts/ocr/excel_report.py.

use std::fs;
use std::io::Write;
use std::path::{Path, PathBuf};
use std::time::{SystemTime, UNIX_EPOCH};

use ::loi as lo;
use bao_cao_5::{Loi, Mau, ThongKe};
use lo::gia::{Tu, V};
use pyo3::prelude::*;
use pyo3::types::{PyDict, PyList, PyString, PyTuple};

use crate::{KHOA_XEM_LAI, KhongChac, Vat, gia};

/// Khóa nội bộ báo cáo cần, ngoài các cột.
const KHOA: [&str; 7] = [
    "_ma_ho_so",
    "_file_gcn",
    "_file_gt",
    "_so_trang",
    "_phan_loai",
    "_thoi_han",
    "_ly_do_chua_dat",
];

fn loi(e: Loi) -> PyErr {
    match e {
        // câu dừng của bản Python (SystemExit) do bản Python viết
        Loi::Mau(_) => KhongChac::new_err("mẫu không đạt cổng kiểm"),
        Loi::KhongChac(s) => KhongChac::new_err(s),
    }
}

fn doc(p: &Path) -> PyResult<Vec<u8>> {
    fs::read(p).map_err(|e| KhongChac::new_err(format!("không đọc được file: {}", e.kind())))
}

fn cac_dong(ds: &Vat<'_>) -> PyResult<Vec<Tu>> {
    let mut ra = Vec::new();
    for r in crate::duyet(ds)? {
        let r = r?;
        let d = r.cast_exact::<PyDict>()?;
        let mut t = Tu::default();
        for (k, v) in d.iter() {
            let k = k.cast_exact::<PyString>()?.to_str()?.to_string();
            if !k.starts_with('_') || k == "_issues" || KHOA.contains(&k.as_str()) || KHOA_XEM_LAI.contains(&k.as_str()) {
                t.0.push((k.into(), gia::vao(&v)?));
            }
        }
        ra.push(t);
    }
    Ok(ra)
}

fn thong_ke(stats: &Vat<'_>) -> PyResult<ThongKe> {
    let d = stats.cast_exact::<PyDict>()?;
    let so = |k: &str| -> PyResult<V> { d.get_item(k)?.map_or(Ok(V::So(0)), |v| gia::vao(&v)) };
    Ok(ThongKe {
        pdf_hop_le: so("pdf_hop_le")?,
        pdf_bo_qua: so("pdf_bo_qua")?,
        pdf_loi: so("pdf_loi")?,
        ho_so: so("ho_so")?,
        bo_qua: match d.get_item("bo_qua")? {
            None => Vec::new(),
            Some(ds) => crate::duyet(&ds)?
                .map(|r| gia::dong(&r?, &["ma_ho_so", "ten_file", "loai", "ly_do"]))
                .collect::<PyResult<_>>()?,
        },
    })
}

/// info của check_template.
fn mau<'py>(py: Python<'py>, m: &Mau) -> PyResult<Bound<'py, PyDict>> {
    let ct = PyDict::new(py);
    for (cot, _, f) in &m.cong_thuc {
        ct.set_item(cot, f)?;
    }
    let dv = PyList::empty(py);
    for (vung, kieu, f) in &m.kiem {
        dv.append((vung, kieu, f))?;
    }
    let d = PyDict::new(py);
    d.set_item("formulas", ct)?;
    d.set_item("dv", dv)?;
    d.set_item("max_col", m.cot_cuoi)?;
    d.set_item("old_rows", m.dong_cu)?;
    d.set_item("external_links", m.lien_ket_ngoai)?;
    d.set_item("defined_names", &m.ten_dinh_nghia)?;
    Ok(d)
}

/// excel_report.check_template
#[pyfunction]
fn kiem_mau_5<'py>(py: Python<'py>, path: PathBuf) -> PyResult<Bound<'py, PyTuple>> {
    let (m, vd) = bao_cao_5::kiem_mau(&doc(&path)?).map_err(loi)?;
    let m = match m {
        // còn vấn đề thì nơi gọi chỉ dùng danh sách vấn đề, nhưng bản Python vẫn trả mô tả
        Some(m) => mau(py, &m)?.into_any(),
        None => py.None().into_bound(py),
    };
    PyTuple::new(py, [m, PyList::new(py, vd)?.into_any()])
}

/// excel_report.write_report: ghi file `ra` (chưa có) → thống kê bổ sung. Hỏng giữa chừng thì không để lại file.
#[pyfunction]
fn ghi_bao_cao_5<'py>(
    template: PathBuf,
    rows: &Vat<'py>,
    ra: PathBuf,
    batch_id: &str,
    stats: &Vat<'py>,
    chua_dat: &Vat<'py>,
    hom_nay: &str,
) -> PyResult<Bound<'py, PyDict>> {
    if ra.exists() {
        return Err(KhongChac::new_err("đã có file báo cáo"));
    }
    let luc = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map_or(0, |d| i64::try_from(d.as_secs()).unwrap_or(0));
    let (b, kq) = bao_cao_5::ghi(
        &doc(&template)?,
        &cac_dong(rows)?,
        &cac_dong(chua_dat)?,
        &thong_ke(stats)?,
        batch_id,
        hom_nay,
        luc,
    )
    .map_err(loi)?;
    let luu = || -> std::io::Result<()> {
        if let Some(d) = ra.parent() {
            fs::create_dir_all(d)?;
        }
        fs::File::create_new(&ra)?.write_all(&b)
    };
    if let Err(e) = luu() {
        if e.kind() != std::io::ErrorKind::AlreadyExists {
            let _ = fs::remove_file(&ra);
        }
        return Err(KhongChac::new_err(format!("không ghi được báo cáo: {}", e.kind())));
    }
    let d = PyDict::new(rows.py());
    d.set_item("dong", kq.dong)?;
    d.set_item("du_CDIJ", kq.dong - kq.can_bo_sung)?;
    d.set_item("can_bo_sung", kq.can_bo_sung)?;
    d.set_item("chua_dat", kq.chua_dat)?;
    d.set_item("mau", mau(rows.py(), &kq.mau)?)?;
    Ok(d)
}

/// excel_report._kiem_tinh_lai
#[pyfunction]
fn kiem_tinh_lai_5(tinh_lai: PathBuf, bao_cao: PathBuf, mong_doi: usize) -> PyResult<(Vec<String>, Vec<String>)> {
    bao_cao_5::kiem_tinh_lai(&doc(&tinh_lai)?, &doc(&bao_cao)?, mong_doi).map_err(loi)
}

pub fn them(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(kiem_mau_5, m)?)?;
    m.add_function(wrap_pyfunction!(ghi_bao_cao_5, m)?)?;
    m.add_function(wrap_pyfunction!(kiem_tinh_lai_5, m)?)
}
