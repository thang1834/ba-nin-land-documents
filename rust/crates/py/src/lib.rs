//! Module Python `banin_loi`: mỗi hàm cùng kết quả, cùng kiểu trả với hàm Python tương ứng (danh sách ở rust/crates/loi/ca/ca.py).
//! Gọi qua scripts/loi_rust.py: TypeError (kiểu tham số không nhận), KhongChac, UnicodeEncodeError (chuỗi có surrogate lẻ) → bản Python.

mod anh;
mod bao_cao;
mod buoc4;
mod don;
mod gia;
mod llm;
mod ma_bia;
mod so_sach;
mod ui_core;

use std::borrow::Cow;
use std::collections::HashSet;

use ::loi as lo;
use lo::Loi;
use lo::dong::{DiaBan, HaiCap};
use lo::gia::V;
use lo::hinh_hoc::Diem;
use lo::ngay::{Ngay, OoNgay};
use lo::nhan::{LoaiNhan, Ma, Nhan};
use lo::quy_doi::{Bang, Muc};
use lo::thon::{Nhom, ThonCu};
use lo::to::{Doan, KhoaSap};
use pyo3::exceptions::{PyException, PyTypeError, PyValueError};
use pyo3::prelude::*;
use pyo3::types::{PyDate, PyDict, PyFloat, PyInt, PyIterator, PyList, PySet, PyString, PyTuple};

pyo3::create_exception!(banin_loi, KhongChac, PyException);

type Vat<'py> = Bound<'py, PyAny>;

fn loi(e: Loi) -> PyErr {
    match e {
        Loi::GiaTri(cau) => PyValueError::new_err(cau),
        Loi::KhongChac(vi_sao) => KhongChac::new_err(vi_sao),
    }
}

fn khong_chac<E>(_: E) -> PyErr {
    KhongChac::new_err("cấu trúc tham số lạ")
}

/// `str(v)` của str, int, float; kiểu khác → TypeError.
fn chuoi<'a>(v: &'a Vat<'_>) -> PyResult<Cow<'a, str>> {
    if let Ok(s) = v.cast::<PyString>() {
        return Ok(Cow::Borrowed(s.to_str()?));
    }
    if v.is_exact_instance_of::<PyInt>() {
        return Ok(Cow::Owned(v.extract::<i64>().map_err(khong_chac)?.to_string()));
    }
    if v.is_exact_instance_of::<PyFloat>() {
        return Ok(Cow::Owned(lo::py::repr(v.extract()?)));
    }
    Err(PyTypeError::new_err("không phải chuỗi"))
}

/// `'' if v is None else str(v)`
fn chu<'a>(v: &'a Vat<'_>) -> PyResult<Cow<'a, str>> {
    if v.is_none() { Ok(Cow::Borrowed("")) } else { chuoi(v) }
}

/// `str(v or '')`
fn chu_hoac<'a>(v: &'a Vat<'_>) -> PyResult<Cow<'a, str>> {
    if v.is_none() || (!v.is_instance_of::<PyString>() && !v.is_truthy()?) {
        Ok(Cow::Borrowed(""))
    } else {
        chuoi(v)
    }
}

/// `v or ''` với v phải là chuỗi.
fn chi_chu<'a>(v: &'a Vat<'_>) -> PyResult<Cow<'a, str>> {
    if v.is_none() {
        return Ok(Cow::Borrowed(""));
    }
    Ok(Cow::Borrowed(v.cast::<PyString>()?.to_str()?))
}

/// v phải là chuỗi (bản Python ném TypeError với None).
fn phai_chu<'a>(v: &'a Vat<'_>) -> PyResult<Cow<'a, str>> {
    Ok(Cow::Borrowed(v.cast::<PyString>()?.to_str()?))
}

/// Hàm chuỗi → chuỗi / bool.
macro_rules! ham_chu {
    ($($ten:ident ($doc:ident) -> $ra:ty = $ham:expr;)*) => {
        $(#[pyfunction]
        fn $ten(s: &Vat<'_>) -> PyResult<$ra> {
            let s = $doc(s)?;
            #[allow(clippy::redundant_closure_call)]
            Ok(($ham)(&s))
        })*
    };
}

ham_chu! {
    khong_dau(chu_hoac) -> String = lo::chu::khong_dau;
    chuan_tdp(chu) -> String = lo::chu::chuan_tdp;
    chuan_hoa_ten(chuoi) -> String = lo::chu::chuan_hoa_ten;
    ten_don_vi(chu) -> String = lo::chu::ten_don_vi;
    loi_ma_phien(chu) -> String = lo::chu::loi_ma_phien;
    loi_don_vi(chu) -> String = lo::chu::loi_don_vi;
    loi_ma_xa(chu_hoac) -> String = lo::ma::loi_ma_xa;
    chuan_to(chu) -> String = lo::to::chuan_to;
    khoa_ma_ho_so(chu) -> String = lo::ma::khoa_ma_ho_so;
    chuan_hoa_ten_cot(chu) -> String = lo::chu::chuan_hoa_ten_cot;
    strip_accents(phai_chu) -> String = lo::chu::strip_accents;
    fold(phai_chu) -> String = lo::chu::fold;
    norm_name(chi_chu) -> String = lo::chu::norm_name;
    parse_area(chi_chu) -> Option<f64> = lo::so::parse_area;
    clean_upper_name(chi_chu) -> String = lo::chu::clean_upper_name;
    khoa_ky_hieu_cu(chi_chu) -> String = lo::ma::khoa_ky_hieu_cu;
    chuan_serial(chi_chu) -> String = lo::ma::chuan_serial;
    khoa_dia_chi(chu_hoac) -> String = lo::dia_chi::khoa;
    bo_nhan(chu_hoac) -> String = lo::dia_chi::bo_nhan;
    dia_chi_goc(chu_hoac) -> String = lo::dia_chi::goc;
    la_cccd(chu_hoac) -> bool = lo::ma::la_cccd;
    la_cmnd(chu_hoac) -> bool = lo::ma::la_cmnd;
    so_to_thua(chu_hoac) -> String = |s: &str| lo::ma::so_to_thua(s).to_string();
    chuan_so_vao_so(chu_hoac) -> String = lo::ma::chuan_so_vao_so;
    khoa_dia_danh(chu_hoac) -> String = lo::chu::khoa_dia_danh;
    la_ma_ddk(chu_hoac) -> bool = lo::ma::la_ma_ddk;
    ma_tam(chu_hoac) -> String = lo::ma::ma_tam;
    ma_loai_dat_don(chu_hoac) -> String = lo::ma::ma_loai_dat_don;
    ten_thu_muc_ho_so(phai_chu) -> String = lo::ma::ten_thu_muc_ho_so;
    ma_tu_thu_muc(chu) -> String = lo::ma::ma_tu_thu_muc;
    nam_sinh(chi_chu) -> String = |s: &str| lo::ngay::nam_sinh(s).to_string();
    chu_chuan(chu) -> String = lo::chu::chu_chuan;
    chu_khong_dau(chu) -> String = lo::chu::chu_khong_dau;
    khong_dau_gon(chu_hoac) -> String = lo::chu::khong_dau_gon;
    chuan_loai_dat(chu_hoac) -> String = lo::ma::chuan_loai_dat;
    bang_ma(chi_chu) -> Option<&'static str> = |s: &str| lo::nhan::bang_ma(s).map(ten_ma);
}

fn ten_ma(m: Ma) -> &'static str {
    match m {
        Ma::Unicode => "unicode",
        Ma::Tcvn3 => "tcvn3",
    }
}

/// None giữ None (bản Python trả nguyên đầu vào rỗng).
macro_rules! ham_giu_none {
    ($($ten:ident = $ham:path;)*) => {
        $(#[pyfunction]
        fn $ten(s: &Vat<'_>) -> PyResult<Option<String>> {
            if s.is_none() {
                return Ok(None);
            }
            Ok(Some($ham(&chi_chu(s)?)))
        })*
    };
}

ham_giu_none! {
    go_ma_kep = lo::nhan::go_ma_kep;
    sua_ky_tu_thay = lo::nhan::sua_ky_tu_thay;
}

#[pyfunction]
fn nfc<'py>(s: &Vat<'py>) -> PyResult<Vat<'py>> {
    let vao = chu(s)?;
    let ra = lo::chu::nfc(&vao);
    if ra == vao && s.is_exact_instance_of::<PyString>() {
        return Ok(s.clone());
    }
    Ok(PyString::new(s.py(), &ra).into_any())
}

#[pyfunction]
fn tdp_tu_ten_file(ten: &Vat<'_>) -> PyResult<String> {
    lo::chu::tdp_tu_ten_file(&chu_hoac(ten)?).map_err(loi)
}

#[pyfunction]
fn digits_close(a: &Vat<'_>, b: &Vat<'_>) -> PyResult<bool> {
    Ok(lo::ma::digits_close(&chi_chu(a)?, &chi_chu(b)?))
}

#[pyfunction]
fn names_close(a: &Vat<'_>, b: &Vat<'_>) -> PyResult<bool> {
    Ok(lo::chu::names_close(&chi_chu(a)?, &chi_chu(b)?))
}

#[pyfunction]
fn ten_cut(a: &Vat<'_>, b: &Vat<'_>) -> PyResult<bool> {
    Ok(lo::chu::ten_cut(&chi_chu(a)?, &chi_chu(b)?))
}

#[pyfunction]
fn kieu_lech(ten_don: &Vat<'_>, ten_hien: &Vat<'_>) -> PyResult<Option<&'static str>> {
    Ok(lo::chu::kieu_lech(&chu(ten_don)?, &chu(ten_hien)?))
}

// ---------------------------------------------------------------- mã, tờ, thửa
#[pyfunction]
fn tach_ma<'py>(s: &Vat<'py>) -> PyResult<Option<Bound<'py, PyTuple>>> {
    lo::ma::tach_ma(&chu_hoac(s)?).map(|m| PyTuple::new(s.py(), m)).transpose()
}

#[pyfunction]
fn c_tu_to_thua(ma_xa: &Vat<'_>, t: &Vat<'_>, u: &Vat<'_>) -> PyResult<String> {
    Ok(lo::ma::c_tu_to_thua(&chi_chu(ma_xa)?, &chu_hoac(t)?, &chu_hoac(u)?))
}

#[pyfunction]
fn c_dong(ma_xa: &Vat<'_>, v: &Vat<'_>, w: &Vat<'_>, t: &Vat<'_>, u: &Vat<'_>) -> PyResult<String> {
    Ok(lo::ma::c_dong(
        &chi_chu(ma_xa)?,
        &chu_hoac(v)?,
        &chu_hoac(w)?,
        &chu_hoac(t)?,
        &chu_hoac(u)?,
    ))
}

/// Ô Excel của Bước 1: None / NaN → ''.
fn o_bang<'a>(v: &'a Vat<'_>) -> PyResult<Cow<'a, str>> {
    if v.is_none() || (v.is_exact_instance_of::<PyFloat>() && v.extract::<f64>()?.is_nan()) {
        Ok(Cow::Borrowed(""))
    } else {
        chuoi(v)
    }
}

#[pyfunction]
fn norm_number_text(value: &Vat<'_>) -> PyResult<String> {
    Ok(lo::to::norm_number_text(&o_bang(value)?).to_string())
}

#[pyfunction]
fn make_key(to: &Vat<'_>, thua: &Vat<'_>) -> PyResult<String> {
    Ok(lo::to::make_key(&o_bang(to)?, &o_bang(thua)?))
}

#[pyfunction]
fn khoa_to_thua(to: &Vat<'_>, thua: &Vat<'_>) -> PyResult<String> {
    Ok(lo::to::khoa_to_thua(&chu(to)?, &chu(thua)?))
}

#[pyfunction]
fn primary_land_code(ma_loai_dat: &Vat<'_>) -> PyResult<String> {
    Ok(lo::ma::primary_land_code(&o_bang(ma_loai_dat)?))
}

#[pyfunction]
fn get_land_category(ma_loai_dat: &Vat<'_>) -> PyResult<&'static str> {
    Ok(lo::ma::get_land_category(&o_bang(ma_loai_dat)?))
}

#[pyfunction]
fn doc_day_to(chuoi_to: &Vat<'_>) -> PyResult<Vec<String>> {
    if chuoi_to.is_instance_of::<PyList>() || chuoi_to.is_instance_of::<PyTuple>() {
        return lo::to::doc_day_to(&cac_chu(chuoi_to)?.join(", ")).map_err(loi);
    }
    match chuoi_to.cast::<PyString>() {
        Ok(s) => lo::to::doc_day_to(s.to_str()?).map_err(loi),
        Err(_) => Ok(Vec::new()),
    }
}

#[pyfunction]
fn chuoi_day_to(ds: &Vat<'_>) -> PyResult<String> {
    if !ds.is_instance_of::<PyList>() && !ds.is_instance_of::<PyTuple>() {
        return Err(PyTypeError::new_err("không phải danh sách"));
    }
    let ds = ds
        .try_iter()?
        .map(|x| Ok(x?.cast::<PyString>()?.to_str()?.to_string()))
        .collect::<PyResult<Vec<_>>>()?;
    lo::to::chuoi_day_to(&ds).map_err(loi)
}

#[pyfunction]
fn khoa_sap_to_thua(k: &Vat<'_>) -> PyResult<(i64, String, i64, String)> {
    lo::to::khoa_sap_to_thua(&chuoi(k)?).map_err(loi)
}

#[pyfunction]
fn khoa_sap<'py>(v: &Vat<'py>) -> PyResult<Option<Vat<'py>>> {
    let py = v.py();
    Ok(match lo::to::khoa_sap(&chu(v)?).map_err(loi)? {
        None => None,
        Some(KhoaSap::So(x)) => Some((0, x, PyTuple::empty(py)).into_pyobject(py)?.into_any()),
        Some(KhoaSap::Chu(cac)) => {
            let doan = cac
                .into_iter()
                .map(|d| match d {
                    Doan::So(n) => (0, n, String::new()).into_pyobject(py),
                    Doan::Chu(s) => (1, 0, s).into_pyobject(py),
                })
                .collect::<PyResult<Vec<_>>>()?;
            Some((1, 0.0, PyTuple::new(py, doan)?).into_pyobject(py)?.into_any())
        }
    })
}

// ---------------------------------------------------------------- ngày
fn thanh_date<'py>(py: Python<'py>, n: Ngay) -> PyResult<Bound<'py, PyDate>> {
    PyDate::new(py, n.nam, n.thang, n.ngay)
}

#[pyfunction]
fn parse_date<'py>(raw: &Vat<'py>) -> PyResult<Option<Bound<'py, PyDate>>> {
    lo::ngay::parse_date(&chi_chu(raw)?).map(|n| thanh_date(raw.py(), n)).transpose()
}

#[pyfunction]
fn ngay<'py>(v: &Vat<'py>) -> PyResult<Option<Bound<'py, PyDate>>> {
    lo::ngay::ngay(&chu_hoac(v)?).map(|n| thanh_date(v.py(), n)).transpose()
}

#[pyfunction]
#[pyo3(signature = (s, nam=false))]
fn doc_ngay<'py>(s: &Vat<'py>, nam: bool) -> PyResult<Option<Vat<'py>>> {
    Ok(match lo::ngay::doc_ngay(&chu_hoac(s)?, nam).map_err(loi)? {
        OoNgay::Trong => None,
        OoNgay::Ngay(n) => Some(thanh_date(s.py(), n)?.into_any()),
        OoNgay::Nam(x) => Some(PyString::new(s.py(), &x).into_any()),
    })
}

// ---------------------------------------------------------------- cấu hình địa bàn từ dict
/// Duyệt được nhiều lần; iterator thì TypeError (đọc dở rồi nhường thì bản Python chỉ còn phần sau).
fn duyet<'py>(v: &Vat<'py>) -> PyResult<Bound<'py, PyIterator>> {
    if v.is_instance_of::<PyIterator>() {
        return Err(PyTypeError::new_err("iterator"));
    }
    v.try_iter()
}

/// Danh sách / tuple / set chuỗi (số thành chuỗi).
fn cac_chu(v: &Vat<'_>) -> PyResult<Vec<String>> {
    duyet(v)?.map(|x| Ok(chuoi(&x?)?.into_owned())).collect()
}

/// `d.get(khoa)`; None của Python coi như thiếu.
fn lay<'py>(d: &Bound<'py, PyDict>, khoa: &str) -> PyResult<Option<Vat<'py>>> {
    Ok(d.get_item(khoa)?.filter(|v| !v.is_none()))
}

fn lay_chu(d: &Bound<'_, PyDict>, khoa: &str) -> PyResult<String> {
    lay(d, khoa)?.map_or(Ok(String::new()), |v| Ok(chuoi(&v)?.into_owned()))
}

fn cac_muc(d: &Bound<'_, PyDict>, khoa: &str) -> PyResult<Vec<Muc>> {
    let Some(ds) = lay(d, khoa)? else {
        return Ok(Vec::new());
    };
    let mot = |m: PyResult<Vat<'_>>| {
        let m = m?;
        let m = m.cast::<PyDict>().map_err(khong_chac)?;
        let so = |k: &str| lay(m, k)?.map_or(Err(khong_chac(())), |v| v.extract::<i64>().map_err(khong_chac));
        Ok(Muc {
            ten: lay_chu(m, "ten")?,
            to_tu: so("to_tu")?,
            to_den: so("to_den")?,
            cong: lay(m, "cong")?.map_or(Ok(0), |v| v.extract::<i64>().map_err(khong_chac))?,
        })
    };
    duyet(&ds)?.map(mot).collect()
}

fn bang_quy_doi(v: &Vat<'_>) -> PyResult<Option<Bang>> {
    if !v.is_truthy()? {
        return Ok(None);
    }
    let d = v.cast::<PyDict>()?;
    let thon = match lay(d, "thon_xa_cu")? {
        Some(t) => t
            .cast::<PyDict>()
            .map_err(khong_chac)?
            .iter()
            .map(|(a, b)| Ok((chuoi(&a)?.into_owned(), chuoi(&b)?.into_owned())))
            .collect::<PyResult<Vec<_>>>()?,
        None => Vec::new(),
    };
    Ok(Some(Bang {
        mac_dinh: cac_muc(d, "mac_dinh")?,
        xa_cu: cac_muc(d, "xa_cu")?,
        xa_moi: lay_chu(d, "xa_moi")?,
        thon_xa_cu: thon,
    }))
}

fn nhom(v: &Vat<'_>) -> PyResult<Nhom> {
    let mot = |(k, v): (Vat<'_>, Vat<'_>)| Ok((chuoi(&k)?.into_owned(), cac_chu(&v)?));
    v.cast::<PyDict>()?.iter().map(mot).collect()
}

fn thon_cu_tu(v: &Vat<'_>) -> PyResult<ThonCu> {
    let mot = |(k, v): (Vat<'_>, Vat<'_>)| Ok((chuoi(&k)?.into_owned(), nhom(&v)?));
    v.cast::<PyDict>()?.iter().map(mot).collect()
}

fn thanh_dict<'py>(py: Python<'py>, n: Nhom) -> PyResult<Bound<'py, PyDict>> {
    let d = PyDict::new(py);
    for (k, v) in n {
        d.set_item(k, v)?;
    }
    Ok(d)
}

// ---------------------------------------------------------------- quy đổi tờ, thôn
#[pyfunction]
fn xa_ngoai(dia_chi_goc: &Vat<'_>, bang: &Vat<'_>) -> PyResult<String> {
    let bang = bang_quy_doi(bang)?.unwrap_or_default();
    lo::quy_doi::xa_ngoai(&chu_hoac(dia_chi_goc)?, &bang).map_err(loi)
}

#[pyfunction]
#[pyo3(signature = (dia_chi_goc, bang, don_vi=None))]
fn chon_xa_cu<'py>(dia_chi_goc: &Vat<'py>, bang: &Vat<'py>, don_vi: Option<&str>) -> PyResult<(Option<Vat<'py>>, String)> {
    let dc = chu_hoac(dia_chi_goc)?;
    let Some(b) = bang_quy_doi(bang)? else {
        return Ok((None, String::new()));
    };
    let (muc, ly_do) = lo::quy_doi::chon_xa_cu(&dc, &b, don_vi).map_err(loi)?;
    let muc = match muc.and_then(|m| b.xa_cu.iter().position(|x| std::ptr::eq(x, m))) {
        Some(i) => Some(bang.get_item("xa_cu")?.get_item(i)?),
        None => None,
    };
    Ok((muc, ly_do))
}

#[pyfunction]
#[pyo3(signature = (t, u, dia_chi_goc, bang, don_vi=None))]
fn to_thua_bddc(
    t: &Vat<'_>,
    u: &Vat<'_>,
    dia_chi_goc: &Vat<'_>,
    bang: &Vat<'_>,
    don_vi: Option<&str>,
) -> PyResult<(String, String, String)> {
    let bang = bang_quy_doi(bang)?;
    lo::quy_doi::to_thua_bddc(&chu_hoac(t)?, &chu_hoac(u)?, &chu_hoac(dia_chi_goc)?, bang.as_ref(), don_vi).map_err(loi)
}

#[pyfunction]
fn thon_theo_to<'py>(to_thon: &Vat<'py>) -> PyResult<Bound<'py, PyDict>> {
    thanh_dict(to_thon.py(), lo::thon::thon_theo_to(&nhom(to_thon)?))
}

#[pyfunction]
fn thon_cu_theo_thon_moi<'py>(to_thon: &Vat<'py>, thon_cu: &Vat<'py>) -> PyResult<Bound<'py, PyDict>> {
    let cac: Vec<String> = cac_chu(to_thon)?;
    thanh_dict(to_thon.py(), lo::thon::thon_cu_theo_thon_moi(&cac, &thon_cu_tu(thon_cu)?))
}

#[pyfunction]
#[pyo3(signature = (cac, to3, thon_cu, noi_khai, theo_cu=false))]
fn thon_cua_thua<'py>(cac: &Vat<'py>, to3: &str, thon_cu: &Vat<'py>, noi_khai: &Vat<'py>, theo_cu: bool) -> PyResult<Bound<'py, PyDict>> {
    let kq = lo::thon::thon_cua_thua(&cac_chu(cac)?, to3, &thon_cu_tu(thon_cu)?, &nhom(noi_khai)?, theo_cu);
    thanh_dict(cac.py(), kq.map_err(loi)?)
}

#[pyfunction]
#[pyo3(signature = (ds, to_2_cap, quy_doi=None))]
fn xa_cu_cua_thon_cu<'py>(ds: &Vat<'py>, to_2_cap: &Vat<'py>, quy_doi: Option<&Vat<'py>>) -> PyResult<Option<Vat<'py>>> {
    let b = quy_doi.map_or(Ok(None), bang_quy_doi)?.unwrap_or_default();
    let i = lo::thon::xa_cu_cua_thon_cu(&cac_chu(ds)?, &cac_chu(to_2_cap)?, &b.xa_cu).map_err(loi)?;
    match (quy_doi, i) {
        (Some(qd), Some(i)) => Ok(Some(qd.get_item("xa_cu")?.get_item(i)?)),
        _ => Ok(None),
    }
}

// ---------------------------------------------------------------- địa chỉ
/// Bảng tra địa chỉ 2 cấp đã đọc từ Excel (`dia_chi.lookup_table()`), dựng một lần rồi dùng nhiều lượt.
#[pyclass(frozen, module = "banin_loi")]
struct BangDiaChi(lo::dia_chi::BangTra);

#[pymethods]
impl BangDiaChi {
    #[new]
    fn moi(tdp: &Bound<'_, PyDict>, phuong: &Bound<'_, PyDict>) -> PyResult<Self> {
        let mut b = lo::dia_chi::BangTra::default();
        for (k, v) in tdp {
            let ds = v
                .try_iter()?
                .map(|x| x?.extract::<(Option<String>, String)>())
                .collect::<PyResult<Vec<_>>>()?;
            b.tdp.insert(k.extract()?, ds);
        }
        for (k, v) in phuong {
            let ds = v
                .try_iter()?
                .map(|x| x?.extract::<(String, String)>())
                .collect::<PyResult<Vec<_>>>()?;
            b.phuong.insert(k.extract()?, ds);
        }
        Ok(BangDiaChi(b))
    }

    /// `dia_chi.normalize`
    fn chuan_hoa<'py>(&self, dia_chi: &Vat<'py>) -> PyResult<Bound<'py, PyDict>> {
        let kq = lo::dia_chi::chuan_hoa(&chu_hoac(dia_chi)?, &self.0);
        let d = PyDict::new(dia_chi.py());
        d.set_item("X", kq.x)?;
        d.set_item("ma_xa", kq.ma_xa)?;
        d.set_item("ok", kq.ok)?;
        d.set_item("ly_do", kq.ly_do)?;
        Ok(d)
    }

    /// `dia_chi.two_levels`: cfg = cấu hình địa chỉ 2 cấp của địa bàn, thon = danh sách thôn, thon_cu = {khóa thôn cũ: [thôn mới]}
    fn hai_cap<'py>(&self, dia_chi: &Vat<'py>, cfg: &Vat<'py>, thon: &Vat<'py>, thon_cu: &Vat<'py>) -> PyResult<Bound<'py, PyDict>> {
        let cfg = if cfg.is_truthy()? { Some(cau_hinh(cfg)?) } else { None };
        let kq = lo::dia_chi::hai_cap(&chu_hoac(dia_chi)?, cfg.as_ref(), &cac_chu(thon)?, &nhom(thon_cu)?, &self.0);
        let d = PyDict::new(dia_chi.py());
        d.set_item("X", kq.x)?;
        d.set_item("ok", kq.ok)?;
        d.set_item("ly_do", kq.ly_do)?;
        Ok(d)
    }
}

fn cau_hinh(v: &Vat<'_>) -> PyResult<lo::dia_chi::CauHinh> {
    let d = v.cast::<PyDict>()?;
    let bat_buoc = |k: &str| lay(d, k)?.map_or(Err(khong_chac(())), |x| Ok(chuoi(&x)?.into_owned()));
    let mut thon_doi = Nhom::new();
    if let Some(t) = lay(d, "thon_doi")? {
        for (k, x) in t.cast::<PyDict>().map_err(khong_chac)? {
            let cac = if x.is_instance_of::<PyList>() {
                cac_chu(&x)?
            } else {
                vec![chuoi(&x)?.into_owned()]
            };
            thon_doi.push((chuoi(&k)?.into_owned(), cac.into_iter().filter(|c| !c.is_empty()).collect()));
        }
    }
    Ok(lo::dia_chi::CauHinh {
        xa_moi: bat_buoc("xa_moi")?,
        tinh_moi: bat_buoc("tinh_moi")?,
        xa_cu: lay(d, "xa_cu")?.map_or(Ok(Vec::new()), |x| cac_chu(&x))?,
        thon_doi,
    })
}

// ---------------------------------------------------------------- dòng rà soát
const KHOA_LOAI: [&str; 3] = ["_loai_ho_so", "C", "_ma_ho_so"];
const KHOA_DU: [&str; 9] = ["_loai_ho_so", "_loai_ca_ho_so", "_ma_ho_so", "C", "D", "I", "J", "T", "U"];
const KHOA_XEM_LAI: [&str; 16] = [
    "_loai_ho_so",
    "_loai_ca_ho_so",
    "_ma_ho_so",
    "C",
    "D",
    "I",
    "J",
    "T",
    "U",
    "X",
    "Z",
    "AA",
    "AE",
    "AF",
    "AJ",
    "AK",
];

#[pyfunction]
fn la_dong_ddk(row: &Vat<'_>) -> PyResult<bool> {
    lo::quy_tac::la_dong_ddk(&gia::dong(row, &KHOA_LOAI)?).map_err(loi)
}

#[pyfunction]
#[pyo3(signature = (ma, ngay_cap, la_don=false))]
fn nguon_goc(ma: &Vat<'_>, ngay_cap: &Vat<'_>, la_don: bool) -> PyResult<&'static str> {
    lo::quy_tac::nguon_goc(&gia::vao(ma)?, &gia::vao(ngay_cap)?, la_don).map_err(loi)
}

#[pyfunction]
#[pyo3(signature = (row, giu_trong_danh_sach=false))]
fn ap_dung_nguon_goc(row: &Vat<'_>, giu_trong_danh_sach: bool) -> PyResult<Vec<(&'static str, String, &'static str)>> {
    let d = gia::dong(row, &["_loai_ho_so", "_ma_ho_so", "C", "D", "Z", "AB", "AE", "AG", "AJ", "AL"])?;
    let doi = lo::quy_tac::ap_dung_nguon_goc(&d, giu_trong_danh_sach).map_err(loi)?;
    for (cot, _, moi) in &doi {
        row.set_item(cot, moi)?;
    }
    Ok(doi)
}

#[pyfunction]
fn cot_giay_to<'py>(row: &Vat<'py>) -> PyResult<Bound<'py, PyDict>> {
    let (bb, be) = lo::quy_tac::cot_giay_to(&gia::dong(row, &["AZ", "I"])?).map_err(loi)?;
    let d = PyDict::new(row.py());
    d.set_item("BB", bb)?;
    d.set_item("BE", be)?;
    Ok(d)
}

#[pyfunction]
fn cot_bat_buoc<'py>(row: &Vat<'py>) -> PyResult<Bound<'py, PyTuple>> {
    PyTuple::new(row.py(), lo::quy_tac::cot_bat_buoc(&gia::dong(row, &KHOA_LOAI)?).map_err(loi)?)
}

#[pyfunction]
fn ly_do_xem_lai(row: &Vat<'_>) -> PyResult<Vec<String>> {
    lo::quy_tac::ly_do_xem_lai(&gia::dong(row, &KHOA_XEM_LAI)?).map_err(loi)
}

#[pyfunction]
fn classify(row: &Vat<'_>) -> PyResult<String> {
    lo::quy_tac::classify(&gia::dong(row, &KHOA_DU)?).map_err(loi)
}

/// ma_xa: kết quả của dia_chi.commune_code cho địa chỉ dòng này.
#[pyfunction]
#[pyo3(signature = (row, ma_xa, bang, don_vi=None))]
fn ap_dung_dia_chi_bddc<'py>(row: &Vat<'py>, ma_xa: &str, bang: &Vat<'py>, don_vi: Option<&str>) -> PyResult<Vat<'py>> {
    let V::Tu(mut d) = gia::vao(row)? else {
        return Err(PyTypeError::new_err("dòng không phải dict"));
    };
    let bang = bang_quy_doi(bang)?;
    lo::quy_tac::ap_dung_dia_chi_bddc(&mut d, &|_| Ok(ma_xa.to_string()), bang.as_ref(), don_vi).map_err(loi)?;
    for (k, v) in &d.0 {
        row.set_item(k.as_ref(), gia::ra(row.py(), v)?)?;
    }
    Ok(row.clone())
}

// ---------------------------------------------------------------- đọc giấy tờ
/// Hai số cuối năm hiện tại.
fn nam_nay(py: Python<'_>) -> PyResult<i64> {
    let nam: i64 = py.get_type::<PyDate>().call_method0("today")?.getattr("year")?.extract()?;
    Ok(nam % 100)
}

fn ra_ds<'py>(py: Python<'py>, ds: Vec<V>) -> PyResult<Vat<'py>> {
    gia::ra(py, &V::Ds(ds))
}

#[pyfunction]
fn parse_gt_page<'py>(pr: &Vat<'py>) -> PyResult<Vat<'py>> {
    let py = pr.py();
    ra_ds(py, lo::the::parse_gt_page(&gia::trang(pr)?, nam_nay(py)?).map_err(loi)?)
}

/// Thẻ không có số và thẻ ghép mềm là chính các dict đưa vào như bản Python.
#[pyfunction]
fn merge_cards<'py>(cards: &Vat<'py>) -> PyResult<(Vat<'py>, Vec<Vat<'py>>)> {
    let (nguoi, le, mem) = lo::the::merge_cards(&gia::vao_ds(cards)?).map_err(loi)?;
    for i in mem {
        cards.get_item(i)?.set_item("ghep_mem", true)?;
    }
    let le = le.into_iter().map(|i| cards.get_item(i)).collect::<PyResult<_>>()?;
    Ok((ra_ds(cards.py(), nguoi)?, le))
}

#[pyfunction]
#[pyo3(signature = (pages, ma_ho_so=""))]
fn parse_gcn_pages<'py>(pages: &Vat<'py>, ma_ho_so: &str) -> PyResult<Vat<'py>> {
    let trang = gia::cac_trang(pages)?;
    gia::ra(pages.py(), &lo::gcn::parse_gcn_pages(&trang, ma_ho_so).map_err(loi)?)
}

#[pyfunction]
fn loai_trang(text: &Vat<'_>) -> PyResult<&'static str> {
    lo::don::loai_trang(&chi_chu(text)?).map_err(loi)
}

#[pyfunction]
fn parse_don_pages<'py>(pages: &Vat<'py>) -> PyResult<Vat<'py>> {
    let trang = duyet(pages)?.map(|x| gia::trang_don(&x?)).collect::<PyResult<Vec<_>>>()?;
    gia::ra(pages.py(), &lo::don::parse_don_pages(&trang).map_err(loi)?)
}

#[pyfunction]
fn ma_tu_don(ma_xa: &Vat<'_>, don: &Vat<'_>) -> PyResult<String> {
    lo::don::ma_tu_don(&chi_chu(ma_xa)?, &gia::vao(don)?).map_err(loi)
}

#[pyfunction]
#[pyo3(signature = (ma, don, persons, orphans, files, ma_xa, so_trang=""))]
fn build_rows_don<'py>(
    ma: &str,
    don: &Vat<'py>,
    persons: &Vat<'py>,
    orphans: &Vat<'py>,
    files: &Vat<'py>,
    ma_xa: &Vat<'py>,
    so_trang: &str,
) -> PyResult<(Vat<'py>, Vec<String>)> {
    let orphans = if orphans.is_none() { Vec::new() } else { gia::vao_ds(orphans)? };
    let (rows, issues) = lo::don::build_rows_don(
        ma,
        &gia::vao(don)?,
        &gia::vao_ds(persons)?,
        &orphans,
        &gia::vao(files)?,
        &chi_chu(ma_xa)?,
        so_trang,
    )
    .map_err(loi)?;
    Ok((ra_ds(don.py(), rows)?, issues))
}

/// ma_xa, hai_cap: hàm của ocr.dia_chi; bang: bảng quy đổi tờ; don_vi: thôn / tổ của phiên.
#[pyfunction]
#[pyo3(signature = (ma_ho_so, gt_persons, gt_orphans, cert, files, ma_xa, hai_cap, bang, don_vi=None))]
#[allow(clippy::too_many_arguments)]
fn build_rows<'py>(
    ma_ho_so: &str,
    gt_persons: &Vat<'py>,
    gt_orphans: &Vat<'py>,
    cert: &Vat<'py>,
    files: &Vat<'py>,
    ma_xa: &Vat<'py>,
    hai_cap: &Vat<'py>,
    bang: &Vat<'py>,
    don_vi: Option<&str>,
) -> PyResult<(Vat<'py>, Vec<String>)> {
    let hong = |_: PyErr| Loi::KhongChac("hàm địa chỉ của Python ném lỗi");
    let goi_hai_cap = |s: &str| -> PyResult<HaiCap> {
        let d = hai_cap.call1((s,))?;
        Ok(HaiCap {
            x: d.get_item("X")?.extract()?,
            ok: d.get_item("ok")?.extract()?,
            ly_do: d.get_item("ly_do")?.extract()?,
        })
    };
    let bang = bang_quy_doi(bang)?;
    let db = DiaBan {
        ma_xa: &|s| ma_xa.call1((s,)).and_then(|x| x.extract()).map_err(hong),
        hai_cap: &|s| goi_hai_cap(s).map_err(hong),
        bang: bang.as_ref(),
        don_vi,
    };
    let cert = if cert.is_truthy()? { Some(gia::vao(cert)?) } else { None };
    let (rows, issues) = lo::dong::build_rows(
        ma_ho_so,
        &gia::vao_ds(gt_persons)?,
        &gia::vao_ds(gt_orphans)?,
        cert.as_ref(),
        &gia::vao(files)?,
        &db,
    )
    .map_err(loi)?;
    Ok((ra_ds(files.py(), rows)?, issues))
}

// ---------------------------------------------------------------- nhãn bản đồ
#[pyfunction]
#[pyo3(signature = (s, mac_dinh=None))]
fn tcvn3_sang_unicode(s: &Vat<'_>, mac_dinh: Option<&str>) -> PyResult<Option<String>> {
    let md = match mac_dinh {
        Some("tcvn3") => Some(Ma::Tcvn3),
        Some(_) => Some(Ma::Unicode),
        None => None,
    };
    if s.is_none() && md != Some(Ma::Tcvn3) {
        return Ok(None);
    }
    Ok(Some(lo::nhan::tcvn3_sang_unicode(&phai_chu(s)?, md)))
}

/// Dòng chữ: None → ''.
fn cac_dong(v: &Vat<'_>) -> PyResult<Vec<String>> {
    duyet(v)?.map(|x| Ok(chi_chu(&x?)?.into_owned())).collect()
}

#[pyfunction]
fn giai_ma_texts<'py>(texts: &Vat<'py>) -> PyResult<Bound<'py, PyList>> {
    let py = texts.py();
    let cac = duyet(texts)?.map(|t| Ok(t?.cast_into::<PyDict>()?)).collect::<PyResult<Vec<_>>>()?;
    let mut nhan = Vec::with_capacity(cac.len());
    for t in &cac {
        let level = lay(t, "level")?.map(|v| v.extract::<String>()).transpose()?;
        let lines = lay(t, "lines")?.ok_or_else(|| khong_chac(()))?;
        nhan.push(Nhan {
            level,
            lines: cac_dong(&lines)?,
        });
    }
    let ra = PyList::empty(py);
    for (t, lines) in cac.iter().zip(lo::nhan::giai_ma_texts(&nhan)) {
        let moi = t.copy()?;
        moi.set_item("lines", lines)?;
        ra.append(moi)?;
    }
    Ok(ra)
}

#[pyfunction]
fn phan_loai_nhan<'py>(dong: &Vat<'py>, ma_loai_dat: &Vat<'py>) -> PyResult<(Option<&'static str>, Option<Vat<'py>>)> {
    let py = dong.py();
    let ma: HashSet<String> = ma_loai_dat.cast::<PySet>()?.iter().map(|x| x.extract()).collect::<PyResult<_>>()?;
    let chu = |s: String| PyString::new(py, &s).into_any();
    Ok(match lo::nhan::phan_loai(&chi_chu(dong)?, &ma) {
        LoaiNhan::So(n) => (Some("so"), Some(n.into_pyobject(py)?.into_any())),
        LoaiNhan::DienTich(x) => (Some("dien_tich"), Some(x.into_pyobject(py)?.into_any())),
        LoaiNhan::LoaiDat(s) => (Some("loai_dat"), Some(chu(s))),
        LoaiNhan::Ten(s) => (Some("ten"), Some(chu(s))),
        LoaiNhan::Khong => (None, None),
    })
}

#[pyfunction]
fn tach_dong(lines: &Vat<'_>) -> PyResult<Vec<String>> {
    Ok(lo::nhan::tach_dong(&cac_dong(lines)?))
}

// ---------------------------------------------------------------- hình học
/// (x, y) hoặc [x, y]; khác → TypeError.
fn diem(v: &Vat<'_>) -> PyResult<Diem> {
    let hai = |n: usize| {
        if n == 2 {
            Ok(())
        } else {
            Err(PyTypeError::new_err("điểm phải có hai tọa độ"))
        }
    };
    if let Ok(t) = v.cast::<PyTuple>() {
        hai(t.len())?;
        return Ok([t.get_item(0)?.extract()?, t.get_item(1)?.extract()?]);
    }
    let l = v.cast::<PyList>()?;
    hai(l.len())?;
    Ok([l.get_item(0)?.extract()?, l.get_item(1)?.extract()?])
}

fn cac_diem(v: &Vat<'_>) -> PyResult<Vec<Diem>> {
    duyet(v)?.map(|p| diem(&p?)).collect()
}

fn cac_duong(v: &Vat<'_>) -> PyResult<Vec<Vec<Diem>>> {
    duyet(v)?.map(|d| cac_diem(&d?)).collect()
}

type CacDuong = Vec<Vec<(f64, f64)>>;

fn thanh_duong(ds: Vec<Vec<Diem>>) -> CacDuong {
    ds.into_iter().map(|d| d.into_iter().map(|[x, y]| (x, y)).collect()).collect()
}

#[pyfunction]
fn dien_tich(pts: &Vat<'_>) -> PyResult<f64> {
    Ok(lo::hinh_hoc::dien_tich(&cac_diem(pts)?))
}

#[pyfunction]
fn tam(pts: &Vat<'_>) -> PyResult<(f64, f64)> {
    let [x, y] = lo::hinh_hoc::tam(&cac_diem(pts)?).map_err(loi)?;
    Ok((x, y))
}

#[pyfunction]
fn khung_bao(pts: &Vat<'_>) -> PyResult<(f64, f64, f64, f64)> {
    let [a, b, c, d] = lo::hinh_hoc::khung_bao(&cac_diem(pts)?).map_err(loi)?;
    Ok((a, b, c, d))
}

#[pyfunction]
fn diem_trong_da_giac(p: &Vat<'_>, pts: &Vat<'_>) -> PyResult<bool> {
    Ok(lo::hinh_hoc::diem_trong_da_giac(diem(p)?, &cac_diem(pts)?))
}

#[pyfunction]
fn noi_dau_mut(doan: &Vat<'_>) -> PyResult<CacDuong> {
    Ok(thanh_duong(lo::hinh_hoc::noi_dau_mut(&cac_duong(doan)?).map_err(loi)?))
}

#[pyfunction]
fn tach_giao_cat(doan: &Vat<'_>) -> PyResult<CacDuong> {
    Ok(thanh_duong(lo::hinh_hoc::tach_giao_cat(cac_duong(doan)?).map_err(loi)?))
}

#[pyfunction]
#[pyo3(signature = (doan, *, tach_cat=false))]
fn dung_da_giac<'py>(doan: &Vat<'py>, tach_cat: bool) -> PyResult<(CacDuong, Bound<'py, PyDict>)> {
    let py = doan.py();
    let vao = cac_duong(doan)?;
    let kq = py.detach(|| lo::hinh_hoc::dung_da_giac(&vao, tach_cat)).map_err(loi)?;
    let tk = PyDict::new(py);
    for (ten, so) in [("dinh", kq.dinh), ("canh", kq.canh), ("canh_cut", kq.canh_cut)] {
        tk.set_item(ten, so)?;
    }
    Ok((thanh_duong(kq.da_giac), tk))
}

#[pymodule]
fn banin_loi(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add("PHIEN_BAN", env!("CARGO_PKG_VERSION"))?;
    m.add("KhongChac", m.py().get_type::<KhongChac>())?;
    m.add("PanicException", m.py().get_type::<pyo3::panic::PanicException>())?;
    m.add_class::<BangDiaChi>()?;
    anh::dang_ky(m)?;
    ma_bia::dang_ky(m)?;
    buoc4::dang_ky(m)?;
    don::dang_ky(m)?;
    llm::dang_ky(m)?;
    ui_core::dang_ky(m)?;
    macro_rules! ham {
        ($($ten:ident),* $(,)?) => { $(m.add_function(wrap_pyfunction!($ten, m)?)?;)* };
    }
    ham!(
        nfc,
        khong_dau,
        chuan_tdp,
        chuan_hoa_ten,
        tdp_tu_ten_file,
        ten_don_vi,
        loi_ma_phien,
        loi_don_vi,
        loi_ma_xa,
        chuan_to,
        doc_day_to,
        chuoi_day_to,
        thon_theo_to,
        thon_cu_theo_thon_moi,
        thon_cua_thua,
        khoa_ma_ho_so,
        chuan_hoa_ten_cot,
        strip_accents,
        fold,
        norm_name,
        parse_date,
        parse_area,
        clean_upper_name,
        khoa_ky_hieu_cu,
        chuan_serial,
        digits_close,
        khoa_dia_chi,
        bo_nhan,
        dia_chi_goc,
        la_cccd,
        la_cmnd,
        ngay,
        so_to_thua,
        chuan_so_vao_so,
        names_close,
        ten_cut,
        khoa_dia_danh,
        xa_ngoai,
        chon_xa_cu,
        to_thua_bddc,
        la_ma_ddk,
        tach_ma,
        ma_tam,
        c_tu_to_thua,
        c_dong,
        ma_loai_dat_don,
        ten_thu_muc_ho_so,
        ma_tu_thu_muc,
        nam_sinh,
        norm_number_text,
        make_key,
        primary_land_code,
        get_land_category,
        khoa_to_thua,
        khoa_sap,
        chu_chuan,
        chu_khong_dau,
        kieu_lech,
        khong_dau_gon,
        khoa_sap_to_thua,
        doc_ngay,
        chuan_loai_dat,
        xa_cu_cua_thon_cu,
        bang_ma,
        go_ma_kep,
        sua_ky_tu_thay,
        tcvn3_sang_unicode,
        giai_ma_texts,
        phan_loai_nhan,
        tach_dong,
        dien_tich,
        tam,
        khung_bao,
        diem_trong_da_giac,
        noi_dau_mut,
        tach_giao_cat,
        dung_da_giac,
        la_dong_ddk,
        nguon_goc,
        ap_dung_nguon_goc,
        cot_giay_to,
        cot_bat_buoc,
        ly_do_xem_lai,
        classify,
        ap_dung_dia_chi_bddc,
        parse_gt_page,
        merge_cards,
        parse_gcn_pages,
        loai_trang,
        parse_don_pages,
        ma_tu_don,
        build_rows_don,
        build_rows,
    );
    bao_cao::them(m)?;
    so_sach::them(m)?;
    // Tên tiếng Anh của hàm Python đã đổi tên (#1045): cùng hàm, tên cũ giữ cho choose()/ca.
    for (cu, moi) in [
        ("chuan_to", "normalize_sheet"),
        ("chuan_tdp", "normalize_tdp"),
        ("tdp_tu_ten_file", "tdp_from_filename"),
        ("doc_day_to", "read_sheet_range"),
        ("parse_gt_page", "parse_id_doc_page"),
        ("dung_da_giac", "build_polygons"),
        ("tcvn3_sang_unicode", "tcvn3_to_unicode"),
    ] {
        m.add(moi, m.getattr(cu)?)?;
    }
    Ok(())
}
