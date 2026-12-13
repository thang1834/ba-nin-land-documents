//! Hàm của `loi::ui_core`: gọi theo tên qua `cua::goi`, mỗi tên một hàm của module.
//! FormSai / LoiForm của bản Python ra `LoiO` (ValueError có thuộc tính `truong`).

use std::borrow::Cow;

use ::loi as lo;
use lo::gia::{Tu, V};
use lo::ngay::Ngay;
use lo::ui_core::ban_do::{self, COT_CHI_TIET, COT_TEN};
use lo::ui_core::cua;
use lo::ui_core::gio::{DAU_TAP, Gio, thanh_tap};
use pyo3::exceptions::{PyTypeError, PyValueError};
use pyo3::prelude::*;
use pyo3::types::{PyCFunction, PyDateTime, PyDict, PyFrozenSet, PyList, PySet, PyString, PyTuple};

use crate::{Vat, chu_hoac, gia, khong_chac, loi};

pyo3::create_exception!(banin_loi, LoiO, PyValueError);

/// Giá trị Python → V, thêm datetime không múi giờ và set so với `gia::vao`.
fn vao(v: &Vat<'_>) -> PyResult<V> {
    if let Ok(d) = v.cast_exact::<PyDict>() {
        let mot = |(k, x): (Vat<'_>, Vat<'_>)| Ok((Cow::Owned(k.cast_exact::<PyString>()?.to_str()?.to_string()), vao(&x)?));
        return Ok(V::Tu(Tu(d.iter().map(mot).collect::<PyResult<_>>()?)));
    }
    if let Ok(l) = v.cast_exact::<PyList>() {
        return Ok(V::Ds(l.iter().map(|x| vao(&x)).collect::<PyResult<_>>()?));
    }
    if let Ok(l) = v.cast_exact::<PyTuple>() {
        return Ok(V::Bo(l.iter().map(|x| vao(&x)).collect::<PyResult<_>>()?));
    }
    if v.is_exact_instance_of::<PySet>() || v.is_exact_instance_of::<PyFrozenSet>() {
        let ds = v.try_iter()?.map(|x| vao(&x?)).collect::<PyResult<_>>()?;
        return Ok(thanh_tap(ds));
    }
    if v.is_exact_instance_of::<PyDateTime>() {
        if !v.getattr("tzinfo")?.is_none() {
            return Err(PyTypeError::new_err("datetime có múi giờ"));
        }
        let so = |k: &str| v.getattr(k)?.extract::<u32>();
        let ngay = Ngay {
            nam: v.getattr("year")?.extract()?,
            thang: v.getattr("month")?.extract()?,
            ngay: v.getattr("day")?.extract()?,
        };
        let giay = so("hour")? * 3600 + so("minute")? * 60 + so("second")?;
        let micro = so("microsecond")?;
        return Ok(Gio { ngay, giay, micro }.thanh_v());
    }
    gia::vao(v)
}

fn ra_ds<'py>(py: Python<'py>, ds: &[V]) -> PyResult<Vec<Vat<'py>>> {
    ds.iter().map(|x| ra(py, x)).collect()
}

/// V → giá trị Python.
fn ra<'py>(py: Python<'py>, v: &V) -> PyResult<Vat<'py>> {
    if let Some(g) = Gio::tu_v(v).map_err(loi)? {
        let so = |x: u32| u8::try_from(x).map_err(khong_chac);
        let (h, m, s) = (so(g.giay / 3600)?, so(g.giay / 60 % 60)?, so(g.giay % 60)?);
        let n = g.ngay;
        return Ok(PyDateTime::new(py, n.nam, n.thang, n.ngay, h, m, s, g.micro, None)?.into_any());
    }
    Ok(match v {
        V::Ds(ds) => PyList::new(py, ra_ds(py, ds)?)?.into_any(),
        V::Bo(ds) => PyTuple::new(py, ra_ds(py, ds)?)?.into_any(),
        V::Tu(Tu(ds)) => {
            if let [(k, V::Ds(x))] = ds.as_slice()
                && k == DAU_TAP
            {
                return Ok(PySet::new(py, ra_ds(py, x)?)?.into_any());
            }
            let d = PyDict::new(py);
            for (k, x) in ds {
                d.set_item(k.as_ref(), ra(py, x)?)?;
            }
            d.into_any()
        }
        v => gia::ra(py, v)?,
    })
}

/// Tham số theo thứ tự của `cua::HAM`; thiếu ở giữa thì TypeError (giá trị mặc định là việc của bản Python).
fn tham_so(ten: &[&str], args: &Bound<'_, PyTuple>, kwargs: Option<&Bound<'_, PyDict>>) -> PyResult<Vec<V>> {
    let la = || PyTypeError::new_err("tham số lạ");
    if args.len() > ten.len() {
        return Err(la());
    }
    let mut ds = args.iter().map(|x| vao(&x)).collect::<PyResult<Vec<V>>>()?;
    let Some(k) = kwargs else { return Ok(ds) };
    for t in ten.iter().skip(ds.len()) {
        match k.get_item(t)? {
            Some(x) => ds.push(vao(&x)?),
            None => break,
        }
    }
    if ds.len() == args.len() + k.len() { Ok(ds) } else { Err(la()) }
}

type Dict<'py> = Bound<'py, PyDict>;

/// `d.get(k)`; None của Python, thiếu dict → None.
fn o<'py>(d: Option<&Dict<'py>>, k: &str) -> PyResult<Option<Vat<'py>>> {
    Ok(match d {
        Some(d) => d.get_item(k)?.filter(|v| !v.is_none()),
        None => None,
    })
}

/// `d.get(k) or ''` phải là chuỗi.
fn o_chu(d: Option<&Dict<'_>>, k: &str) -> PyResult<Cow<'static, str>> {
    Ok(match o(d, k)? {
        Some(v) => Cow::Owned(v.cast::<PyString>()?.to_str()?.to_string()),
        None => Cow::Borrowed(""),
    })
}

/// `ban_do.tim_theo_chu`: chỉ đọc các ô cần của từng thửa.
#[pyfunction]
#[pyo3(signature = (gd1, cap_nhat=None, chuoi=None, toi_da=None))]
fn tim_theo_chu<'py>(
    gd1: &Vat<'py>,
    cap_nhat: Option<&Vat<'py>>,
    chuoi: Option<&Vat<'py>>,
    toi_da: Option<&Vat<'py>>,
) -> PyResult<(Vat<'py>, i64)> {
    let py = gd1.py();
    // âm / quá lớn: lát cắt của Python khác, nhường (trước 23/11/2026 OverflowError lọt ra ngoài vỏ chọn bản)
    let toi_da = toi_da.map_or(Ok(200), |v| v.extract::<usize>().map_err(khong_chac))?;
    let gd1 = gd1.cast_exact::<PyDict>()?;
    let cn = match cap_nhat {
        Some(c) if c.is_truthy()? => c.cast_exact::<PyDict>()?.clone(),
        _ => PyDict::new(py),
    };
    let mot = |ma: &Vat<'py>, r: Option<Dict<'py>>| {
        let c = match cn.get_item(ma)? {
            Some(c) if c.is_truthy()? => Some(c.cast_exact::<PyDict>()?.clone()),
            _ => None,
        };
        let [k0, k1, k2] = COT_TEN;
        let ten = [o_chu(c.as_ref(), k0)?, o_chu(r.as_ref(), k1)?, o_chu(r.as_ref(), k2)?];
        let ma: Cow<'static, str> = Cow::Owned(ma.cast_exact::<PyString>()?.to_str()?.to_string());
        Ok::<_, PyErr>((ma, ten, r))
    };
    let trong = gd1.iter().map(|(ma, r)| mot(&ma, Some(r.cast_exact::<PyDict>()?.clone())));
    let ngoai = cn
        .iter()
        .filter(|(ma, _)| !gd1.contains(ma).unwrap_or(false))
        .map(|(ma, _)| mot(&ma, None));
    let chi_tiet = |r: &Option<Dict<'py>>| -> Result<[V; 6], Vo> {
        let mut ra = [V::from(""), V::from(""), V::from(""), V::from(""), V::from(""), V::from("")];
        for (x, k) in ra.iter_mut().zip(COT_CHI_TIET) {
            if let Some(v) = o(r.as_ref(), k)?
                && v.is_truthy()?
            {
                *x = vao(&v)?;
            }
        }
        Ok(ra)
    };
    let chuoi = chuoi.map_or(Ok(Cow::Borrowed("")), chu_hoac)?;
    let thua = trong.chain(ngoai).map(|x| x.map_err(Vo));
    let (dong, n) = ban_do::tim_theo_chu(thua, &chuoi, toi_da, chi_tiet).map_err(|e| e.0)?;
    Ok((ra(py, &V::Ds(dong))?, n))
}

/// PyErr nhận được `Loi` (hai kiểu của crate ngoài, không viết From thẳng được).
struct Vo(PyErr);

impl From<lo::Loi> for Vo {
    fn from(e: lo::Loi) -> Vo {
        Vo(loi(e))
    }
}

impl From<PyErr> for Vo {
    fn from(e: PyErr) -> Vo {
        Vo(e)
    }
}

pub fn dang_ky(m: &Bound<'_, PyModule>) -> PyResult<()> {
    let py = m.py();
    m.add("LoiO", py.get_type::<LoiO>())?;
    for &(ten, ten_tham_so) in cua::HAM {
        let ten_c = std::ffi::CString::new(ten)?;
        let f = move |args: &Bound<'_, PyTuple>, kwargs: Option<&Bound<'_, PyDict>>| -> PyResult<Py<PyAny>> {
            let py = args.py();
            let ds = tham_so(ten_tham_so, args, kwargs)?;
            match cua::goi(ten, &ds) {
                Some(Ok(Ok(v))) => Ok(ra(py, &v)?.unbind()),
                Some(Ok(Err(e))) => {
                    let x = LoiO::new_err(e.cau);
                    x.value(py).setattr("truong", e.truong)?;
                    Err(x)
                }
                Some(Err(e)) => Err(loi(e)),
                None => Err(khong_chac(())),
            }
        };
        // tên sống suốt tiến trình: hàm của module không bao giờ bị gỡ
        let ten_c = Box::leak(ten_c.into_boxed_c_str());
        m.add(ten, PyCFunction::new_closure(py, Some(ten_c), None, f)?)?;
    }
    m.add_function(wrap_pyfunction!(tim_theo_chu, m)?)
}
