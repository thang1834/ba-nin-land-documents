//! Sổ sách xlsx (crates/so_sach) cho scripts/ocr/review.py, ban_giao.py, quy_chu.py, ui/core/chia_gop_ra_soat.py.
//!
//! Hàm sửa file nhận thêm `ra`: None = sửa đúng file như hàm Python; khác None = đọc file, ghi kết quả ra `ra`, không sao lưu, không kiểm
//! giờ sửa (chế độ so của scripts/loi_rust.py).

use std::collections::BTreeSet;
use std::path::PathBuf;

use ::loi as lo;
use lo::gia::{Tu, V};
use pyo3::exceptions::{PyKeyError, PyOSError, PyRuntimeError, PySystemExit, PyTypeError, PyValueError};
use pyo3::prelude::*;
use pyo3::types::{PyBytes, PyDate, PyDateTime, PyDelta, PyDict, PyList, PySet, PyString, PyTime};
use so_sach::Loi;
use xlsx::{GiaTri, Luc};

use crate::{KhongChac, Vat, gia};

fn loi(py: Python<'_>, e: Loi) -> PyErr {
    let e = match e {
        Loi::KhongChac(s) => return KhongChac::new_err(s),
        Loi::Py(e) => e,
    };
    match e {
        cau_hinh::Loi::GiaTri(c) => PyValueError::new_err(c),
        cau_hinh::Loi::Dung(c) => PySystemExit::new_err(c),
        cau_hinh::Loi::Chay(c) => PyRuntimeError::new_err(c),
        cau_hinh::Loi::Khac("KeyError", c) => PyKeyError::new_err(c),
        cau_hinh::Loi::Khac("BangDaDoi", c) => {
            match py
                .import("ocr.review")
                .and_then(|m| m.getattr("BangDaDoi"))
                .and_then(|l| l.call1((c,)))
            {
                Ok(v) => PyErr::from_value(v),
                Err(_) => KhongChac::new_err("không có lớp BangDaDoi"),
            }
        }
        e @ cau_hinh::Loi::Tep(..) => {
            let ten = e.ten();
            let cau_hinh::Loi::Tep(p, io) = e else {
                return KhongChac::new_err("lỗi file");
            };
            let (so, cau) = match ten {
                "FileNotFoundError" => (2, "No such file or directory"),
                "PermissionError" => (13, "Permission denied"),
                "FileExistsError" => (17, "File exists"),
                "IsADirectoryError" => (21, "Is a directory"),
                _ => return KhongChac::new_err(format!("lỗi file: {}", io.kind())),
            };
            PyOSError::new_err((so, cau, p.to_string_lossy().into_owned()))
        }
        _ => KhongChac::new_err("lỗi khác bản Python"),
    }
}

fn ds_dong(v: &Vat<'_>) -> PyResult<Vec<Tu>> {
    crate::duyet(v)?
        .map(|r| match gia::vao(&r?)? {
            V::Tu(t) => Ok(t),
            _ => Err(PyTypeError::new_err("dòng không phải dict")),
        })
        .collect()
}

/// Khóa nội bộ của dòng Bước 4 bảng rà soát dùng tới (khóa khác bỏ: có thể mang kiểu không đổi được như set).
const KHOA_B4: [&str; 10] = [
    "_id",
    "_ma_ho_so",
    "_phan_loai",
    "_rel",
    "_issues",
    "_file_gcn",
    "_file_gt",
    "_so_trang",
    "_fields_src",
    "_loai_ho_so",
];

/// Một dòng Bước 4 (validate.build_rows): cột báo cáo + khóa của KHOA_B4.
fn dong_b4(r: &Vat<'_>) -> PyResult<Tu> {
    let d = r.cast_exact::<PyDict>()?;
    let mut t = Tu::default();
    for (k, v) in d.iter() {
        let k = k.cast_exact::<PyString>()?.to_str()?.to_string();
        let giu = so_sach::ra_soat::COT.iter().any(|(c, _)| *c == k) || KHOA_B4.contains(&k.as_str());
        if giu {
            t.0.push((k.into(), gia::vao(&v)?));
        }
    }
    Ok(t)
}

fn ds_b4(v: &Vat<'_>) -> PyResult<Vec<Tu>> {
    crate::duyet(v)?.map(|r| dong_b4(&r?)).collect()
}

fn dong_ra<'py>(py: Python<'py>, ds: &[Tu]) -> PyResult<Bound<'py, PyList>> {
    let l = PyList::empty(py);
    for t in ds {
        let d = gia::ra(py, &V::Tu(t.clone()))?;
        if let Some(V::Ds(v)) = t.lay("_yellow") {
            let s = PySet::empty(py)?;
            for x in v {
                s.add(gia::ra(py, x)?)?;
            }
            d.set_item("_yellow", s)?;
        }
        l.append(d)?;
    }
    Ok(l)
}

/// Giá trị một ô như openpyxl trả.
fn o_ra<'py>(py: Python<'py>, g: &GiaTri) -> PyResult<Vat<'py>> {
    Ok(match g {
        GiaTri::Rong => py.None().into_bound(py),
        GiaTri::Chu(s) | GiaTri::Loi(s) | GiaTri::CongThuc(s) => PyString::new(py, s).into_any(),
        GiaTri::Nguyen(n) => n.into_pyobject(py)?.into_any(),
        GiaTri::Thuc(x) => x.into_pyobject(py)?.into_any(),
        GiaTri::Dung(b) => b.into_pyobject(py)?.to_owned().into_any(),
        GiaTri::Luc(Luc::Ngay(n)) => PyDate::new(py, n.nam, n.thang, n.ngay)?.into_any(),
        GiaTri::Luc(Luc::NgayGio(t)) => {
            let (n, g) = (t.ngay, t.gio);
            let gio = |x: u32| u8::try_from(x).unwrap_or(0);
            PyDateTime::new(py, n.nam, n.thang, n.ngay, gio(g.gio), gio(g.phut), gio(g.giay), g.micro, None)?.into_any()
        }
        GiaTri::Luc(Luc::Gio(g)) => {
            let gio = |x: u32| u8::try_from(x).unwrap_or(0);
            PyTime::new(py, gio(g.gio), gio(g.phut), gio(g.giay), g.micro, None)?.into_any()
        }
        GiaTri::Luc(Luc::Khoang(us)) => {
            let ngay = i32::try_from(us.div_euclid(86_400_000_000)).map_err(|_| KhongChac::new_err("khoảng quá lớn"))?;
            let du = us.rem_euclid(86_400_000_000);
            let (giay, micro) = (
                i32::try_from(du / 1_000_000).unwrap_or(0),
                i32::try_from(du % 1_000_000).unwrap_or(0),
            );
            PyDelta::new(py, ngay, giay, micro, false)?.into_any()
        }
        GiaTri::DoiTuong => return Err(KhongChac::new_err("ô công thức mảng")),
    })
}

/// dict / list Python → JSON kiểu Python qua json.dumps (cùng giá trị).
fn json_vao(v: &Vat<'_>) -> PyResult<cau_hinh::json::J> {
    let s: String = v.py().import("json")?.call_method1("dumps", (v,))?.extract()?;
    cau_hinh::json::doc(&s).map_err(|_| KhongChac::new_err("JSON lạ"))
}

fn json_ra<'py>(py: Python<'py>, j: &cau_hinh::json::J) -> PyResult<Vat<'py>> {
    py.import("json")?.call_method1("loads", (cau_hinh::json::ghi(j, None, false),))
}

/// `if backup_dir:`
fn thu_muc(v: Option<PathBuf>) -> Option<PathBuf> {
    v.filter(|p| !p.as_os_str().is_empty())
}

// ---------------------------------------------------------------- bảng rà soát
/// review.read_review
#[pyfunction]
#[pyo3(signature = (path, full = false))]
fn doc_ra_soat<'py>(py: Python<'py>, path: PathBuf, full: bool) -> PyResult<Bound<'py, PyList>> {
    let ds = so_sach::ra_soat::doc(&path, full).map_err(|e| loi(py, e))?;
    dong_ra(py, &ds)
}

/// review.review_ids
#[pyfunction]
fn cac_id_ra_soat(py: Python<'_>, path: PathBuf) -> PyResult<BTreeSet<String>> {
    so_sach::ra_soat::cac_id(&path).map_err(|e| loi(py, e))
}

fn bo_ho_so(v: &Vat<'_>) -> PyResult<Vec<(V, V, V)>> {
    let d = v.cast::<PyDict>()?;
    let mut ra = Vec::new();
    for (k, x) in d.iter() {
        let x = gia::vao(&x)?;
        let (V::Bo(g) | V::Ds(g)) = &x else {
            return Err(PyTypeError::new_err("số hồ sơ không phải cặp"));
        };
        let [a, b] = g.as_slice() else {
            return Err(PyTypeError::new_err("số hồ sơ không phải cặp"));
        };
        ra.push((gia::vao(&k)?, a.clone(), b.clone()));
    }
    Ok(ra)
}

/// review.write_review
#[pyfunction]
#[pyo3(signature = (path, rows, skipped, ho_so_counts, ra = None))]
fn tao_ra_soat(
    py: Python<'_>,
    path: PathBuf,
    rows: &Vat<'_>,
    skipped: &Vat<'_>,
    ho_so_counts: &Vat<'_>,
    ra: Option<PathBuf>,
) -> PyResult<()> {
    let (rows, bo_qua, ho_so) = (ds_b4(rows)?, ds_dong(skipped)?, bo_ho_so(ho_so_counts)?);
    so_sach::ra_soat::tao(&path, ra.as_deref(), &rows, &bo_qua, &ho_so).map_err(|e| loi(py, e))
}

/// review._write_review
#[pyfunction]
#[pyo3(signature = (path, changes, new_rows, backup_dir, ra = None))]
fn sua_ra_soat(
    py: Python<'_>,
    path: PathBuf,
    changes: &Vat<'_>,
    new_rows: &Vat<'_>,
    backup_dir: Option<PathBuf>,
    ra: Option<PathBuf>,
) -> PyResult<(usize, usize)> {
    let mut doi = Vec::new();
    for (k, v) in changes.cast::<PyDict>()?.iter() {
        let V::Tu(t) = gia::vao(&v)? else {
            return Err(PyTypeError::new_err("sửa không phải dict"));
        };
        doi.push((k.cast_exact::<PyString>()?.to_str()?.to_string(), t));
    }
    let moi = ds_dong(new_rows)?;
    so_sach::ra_soat::sua(&path, ra.as_deref(), &doi, &moi, thu_muc(backup_dir).as_deref()).map_err(|e| loi(py, e))
}

/// review._delete_row (thân xoa_dong_review)
#[pyfunction]
#[pyo3(signature = (path, row_id, backup_dir, ra = None))]
fn xoa_dong_ra_soat<'py>(
    py: Python<'py>,
    path: PathBuf,
    row_id: &str,
    backup_dir: Option<PathBuf>,
    ra: Option<PathBuf>,
) -> PyResult<Bound<'py, PyDict>> {
    let cu = so_sach::ra_soat::xoa_dong(&path, ra.as_deref(), row_id, thu_muc(backup_dir).as_deref()).map_err(|e| loi(py, e))?;
    let d = PyDict::new(py);
    for (t, g) in &cu {
        d.set_item(t, o_ra(py, g)?)?;
    }
    Ok(d)
}

/// review._append (thân noi_review)
#[pyfunction]
#[pyo3(signature = (path, rows, skipped, ho_so_counts, cho_loai_bo, ghi_chu_loai_bo, backup_dir, lan_thu, dong_cu, ra = None))]
#[allow(clippy::too_many_arguments)]
fn noi_ra_soat(
    py: Python<'_>,
    path: PathBuf,
    rows: &Vat<'_>,
    skipped: &Vat<'_>,
    ho_so_counts: &Vat<'_>,
    cho_loai_bo: &Vat<'_>,
    ghi_chu_loai_bo: &str,
    backup_dir: Option<PathBuf>,
    lan_thu: usize,
    dong_cu: &Vat<'_>,
    ra: Option<PathBuf>,
) -> PyResult<(usize, usize, Vec<String>)> {
    let (rows, bo_qua, ho_so) = (ds_b4(rows)?, ds_dong(skipped)?, bo_ho_so(ho_so_counts)?);
    let cho: Vec<String> = crate::duyet(cho_loai_bo)?
        .map(|x| Ok(x?.cast_exact::<PyString>()?.to_str()?.to_string()))
        .collect::<PyResult<_>>()?;
    let mut cu = Vec::new();
    if !dong_cu.is_none() {
        for (k, v) in dong_cu.cast::<PyDict>()?.iter() {
            let may = if v.is_none() { None } else { Some(dong_b4(&v)?) };
            cu.push((k.cast_exact::<PyString>()?.to_str()?.to_string(), may));
        }
    }
    let sao_luu = thu_muc(backup_dir);
    let n = so_sach::ra_soat::Noi {
        rows: &rows,
        bo_qua: &bo_qua,
        ho_so: &ho_so,
        cho_loai_bo: &cho,
        ghi_chu_loai_bo,
        sao_luu: sao_luu.as_deref(),
        lan_thu,
        dong_cu: &cu,
    };
    so_sach::ra_soat::noi(&path, ra.as_deref(), &n).map_err(|e| loi(py, e))
}

// ---------------------------------------------------------------- chia bảng
fn tap_chu(v: &Vat<'_>) -> PyResult<BTreeSet<String>> {
    crate::duyet(v)?
        .map(|x| Ok(x?.cast_exact::<PyString>()?.to_str()?.to_string()))
        .collect()
}

/// chia_gop_ra_soat.filter_table
#[pyfunction]
fn loc_bang_ra_soat(py: Python<'_>, nguon: PathBuf, dich: PathBuf, mas: &Vat<'_>, dau: &Vat<'_>) -> PyResult<usize> {
    so_sach::chia::loc_bang(&nguon, &dich, &tap_chu(mas)?, &json_vao(dau)?).map_err(|e| loi(py, e))
}

/// chia_gop_ra_soat.read_split_header
#[pyfunction]
fn doc_dau_chia<'py>(py: Python<'py>, path: PathBuf) -> PyResult<Vat<'py>> {
    match so_sach::chia::doc_dau_chia(&path).map_err(|e| loi(py, e))? {
        Some(j) => json_ra(py, &j),
        None => Ok(py.None().into_bound(py)),
    }
}

/// chia_gop_ra_soat.split_session: td = (DOT, HO_SO, MANIFEST, TONG_KET), luc = 'YYYY-MM-DDTHH:MM:SS' → (chia.json, thư mục).
#[pyfunction]
#[allow(clippy::too_many_arguments)]
fn chia_phien_ra_soat<'py>(
    py: Python<'py>,
    td: (PathBuf, PathBuf, PathBuf, PathBuf),
    bang: PathBuf,
    phien: &str,
    giao: &Vat<'py>,
    tien_to_zip: &str,
    luc: &str,
) -> PyResult<(Vat<'py>, PathBuf)> {
    let mut ds = Vec::new();
    for x in crate::duyet(giao)? {
        let (ten, ma): (String, Vat<'_>) = x?.extract()?;
        let ma: Vec<String> = crate::duyet(&ma)?.map(|m| m?.extract()).collect::<PyResult<_>>()?;
        ds.push((ten, ma));
    }
    let luc = chrono::NaiveDateTime::parse_from_str(luc, "%Y-%m-%dT%H:%M:%S").map_err(|_| PyTypeError::new_err("giờ lạ"))?;
    let duong = cau_hinh::duong_dan::Phien {
        dot: td.0.clone(),
        phan_loai: td.0.join("phan_loai"),
        bieu_mau: td.0.join("bieu_mau"),
        ho_so: td.1,
        manifest: td.2,
        tong_ket: td.3,
        ra_soat: td.0.join("ra_soat.xlsx"),
        bao_cao: td.0.join("bao_cao"),
        danh_gia: td.0.join("danh_gia"),
        log: td.0.join("log"),
        ra_soat_backup: td.0.join("log"),
    };
    let (j, d) = so_sach::chia::chia_phien(&duong, &bang, phien, &ds, tien_to_zip, luc).map_err(|e| loi(py, e))?;
    Ok((json_ra(py, &j)?, d))
}

// ---------------------------------------------------------------- sổ bàn giao
fn dong_so(dong: &Vat<'_>) -> PyResult<Vec<cau_hinh::json::Tu>> {
    match json_vao(dong)? {
        cau_hinh::json::J::Ds(ds) => ds
            .into_iter()
            .map(|d| match d {
                cau_hinh::json::J::Tu(t) => Ok(t),
                _ => Err(PyTypeError::new_err("dòng sổ không phải dict")),
            })
            .collect(),
        _ => Err(PyTypeError::new_err("sổ không phải danh sách")),
    }
}

/// ban_giao.noi_dung
#[pyfunction]
fn noi_dung_ban_giao<'py>(py: Python<'py>, dong: &Vat<'py>) -> PyResult<Bound<'py, PyBytes>> {
    let b = so_sach::ban_giao::noi_dung(&dong_so(dong)?).map_err(|e| loi(py, e))?;
    Ok(PyBytes::new(py, &b))
}

/// ban_giao._ghi
#[pyfunction]
fn ghi_so_ban_giao(py: Python<'_>, path: PathBuf, dong: &Vat<'_>) -> PyResult<()> {
    so_sach::ban_giao::ghi(&path, &dong_so(dong)?).map_err(|e| loi(py, e))
}

// ---------------------------------------------------------------- quy chủ
/// quy_chu.doc_nhat_ky
#[pyfunction]
fn doc_nhat_ky_quy_chu<'py>(py: Python<'py>, path: PathBuf) -> PyResult<Bound<'py, PyList>> {
    let ds = so_sach::quy_chu::doc_nhat_ky(&path).map_err(|e| loi(py, e))?;
    dong_ra(py, &ds)
}

/// quy_chu._ghi_nk (thân ghi_nhat_ky; luc: giờ ghi, may: tên máy cho ô trống)
#[pyfunction]
#[pyo3(signature = (path, dong, luc, may, ra = None))]
fn ghi_nhat_ky_quy_chu(py: Python<'_>, path: PathBuf, dong: &Vat<'_>, luc: &str, may: &str, ra: Option<PathBuf>) -> PyResult<()> {
    so_sach::quy_chu::ghi_nhat_ky(&path, ra.as_deref(), &ds_dong(dong)?, luc, may).map_err(|e| loi(py, e))
}

fn tu_ra<'py>(py: Python<'py>, ds: &[(String, Tu)]) -> PyResult<Bound<'py, PyDict>> {
    let d = PyDict::new(py);
    for (k, t) in ds {
        d.set_item(k, gia::ra(py, &V::Tu(t.clone()))?)?;
    }
    Ok(d)
}

/// quy_chu.moi_nhat
#[pyfunction]
#[pyo3(signature = (nhat_ky, tdp = None))]
fn moi_nhat_quy_chu<'py>(py: Python<'py>, nhat_ky: &Vat<'py>, tdp: Option<&str>) -> PyResult<Bound<'py, PyDict>> {
    let nk = ds_dong(nhat_ky)?;
    if nk.iter().flat_map(|t| &t.0).any(|(_, v)| v.chu().is_none()) {
        return Err(PyTypeError::new_err("ô nhật ký không phải chữ"));
    }
    tu_ra(py, &so_sach::quy_chu::moi_nhat(&nk, tdp).map_err(|e| loi(py, e))?)
}

/// quy_chu._ap_file: can = moi_nhat(...), dau = (st_mtime_ns, st_size) lúc bắt đầu.
#[pyfunction]
#[pyo3(signature = (path, can, dau, ra = None))]
fn ap_quy_chu<'py>(py: Python<'py>, path: PathBuf, can: &Vat<'py>, dau: (i128, u64), ra: Option<PathBuf>) -> PyResult<Bound<'py, PyDict>> {
    let mut ds = Vec::new();
    for (k, v) in can.cast::<PyDict>()?.iter() {
        let V::Tu(t) = gia::vao(&v)? else {
            return Err(PyTypeError::new_err("giá trị mới không phải dict"));
        };
        ds.push((k.cast_exact::<PyString>()?.to_str()?.to_string(), t));
    }
    let kq = so_sach::quy_chu::ap_file(&path, ra.as_deref(), &ds, dau).map_err(|e| loi(py, e))?;
    let d = PyDict::new(py);
    d.set_item("o", kq.o)?;
    d.set_item("thua", kq.thua)?;
    d.set_item("thieu", PyList::new(py, kq.thieu)?)?;
    Ok(d)
}

pub fn them(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(doc_ra_soat, m)?)?;
    m.add_function(wrap_pyfunction!(cac_id_ra_soat, m)?)?;
    m.add_function(wrap_pyfunction!(tao_ra_soat, m)?)?;
    m.add_function(wrap_pyfunction!(sua_ra_soat, m)?)?;
    m.add_function(wrap_pyfunction!(xoa_dong_ra_soat, m)?)?;
    m.add_function(wrap_pyfunction!(noi_ra_soat, m)?)?;
    m.add_function(wrap_pyfunction!(loc_bang_ra_soat, m)?)?;
    m.add_function(wrap_pyfunction!(doc_dau_chia, m)?)?;
    m.add_function(wrap_pyfunction!(chia_phien_ra_soat, m)?)?;
    m.add_function(wrap_pyfunction!(noi_dung_ban_giao, m)?)?;
    m.add_function(wrap_pyfunction!(ghi_so_ban_giao, m)?)?;
    m.add_function(wrap_pyfunction!(doc_nhat_ky_quy_chu, m)?)?;
    m.add_function(wrap_pyfunction!(ghi_nhat_ky_quy_chu, m)?)?;
    m.add_function(wrap_pyfunction!(moi_nhat_quy_chu, m)?)?;
    m.add_function(wrap_pyfunction!(ap_quy_chu, m)?)?;
    Ok(())
}
