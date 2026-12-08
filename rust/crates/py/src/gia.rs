//! Đổi giá trị Python ↔ `loi::gia::V`, và đọc extract.PageRead.

use std::borrow::Cow;
use std::collections::HashMap;
use std::sync::Arc;

use ::loi as lo;
use lo::gia::{Tu, V};
use lo::ngay::Ngay;
use lo::trang::{Trang, Tu as TuOcr};
use pyo3::exceptions::PyTypeError;
use pyo3::prelude::*;
use pyo3::types::{PyBool, PyDate, PyDateTime, PyDict, PyFloat, PyInt, PyList, PyString, PyTuple};

use crate::{Vat, khong_chac, thanh_date};

/// Giá trị Python → V; kiểu khác (datetime, numpy…) → TypeError.
pub fn vao(v: &Vat<'_>) -> PyResult<V> {
    if v.is_none() {
        return Ok(V::Rong);
    }
    if let Ok(s) = v.cast_exact::<PyString>() {
        return Ok(V::Chu(s.to_str()?.to_string()));
    }
    if v.is_exact_instance_of::<PyBool>() {
        return Ok(V::Dung(v.extract()?));
    }
    if v.is_exact_instance_of::<PyInt>() {
        return Ok(V::So(v.extract::<i64>().map_err(khong_chac)?));
    }
    if v.is_exact_instance_of::<PyFloat>() {
        return Ok(V::Thuc(v.extract()?));
    }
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
    if v.is_instance_of::<PyDate>() && !v.is_instance_of::<PyDateTime>() {
        return Ok(V::Ngay(Ngay {
            nam: v.getattr("year")?.extract()?,
            thang: v.getattr("month")?.extract()?,
            ngay: v.getattr("day")?.extract()?,
        }));
    }
    Err(PyTypeError::new_err("kiểu không nhận"))
}

/// Danh sách Python → các V; không phải list → TypeError.
pub fn vao_ds(v: &Vat<'_>) -> PyResult<Vec<V>> {
    v.cast_exact::<PyList>()?.iter().map(|x| vao(&x)).collect()
}

/// Các khóa cần dùng của một dòng.
pub fn dong(row: &Vat<'_>, khoa: &[&'static str]) -> PyResult<Tu> {
    let d = row.cast_exact::<PyDict>()?;
    let mut ra = Tu::default();
    for &k in khoa {
        if let Some(v) = d.get_item(k)? {
            ra.0.push((Cow::Borrowed(k), vao(&v)?));
        }
    }
    Ok(ra)
}

/// V → giá trị Python; phần dùng chung ra cùng một đối tượng.
pub struct Ra<'py> {
    py: Python<'py>,
    chung: HashMap<*const V, Vat<'py>>,
}

pub fn ra<'py>(py: Python<'py>, v: &V) -> PyResult<Vat<'py>> {
    Ra { py, chung: HashMap::new() }.mot(v)
}

impl<'py> Ra<'py> {
    fn mot(&mut self, v: &V) -> PyResult<Vat<'py>> {
        let py = self.py;
        Ok(match v {
            V::Rong => py.None().into_bound(py),
            V::Dung(b) => PyBool::new(py, *b).to_owned().into_any(),
            V::So(n) => n.into_pyobject(py)?.into_any(),
            V::Thuc(x) => PyFloat::new(py, *x).into_any(),
            V::Chu(s) => PyString::new(py, s).into_any(),
            V::Ngay(n) => thanh_date(py, *n)?.into_any(),
            V::Ds(ds) => {
                let l = PyList::empty(py);
                for x in ds {
                    l.append(self.mot(x)?)?;
                }
                l.into_any()
            }
            V::Bo(ds) => {
                let l = ds.iter().map(|x| self.mot(x)).collect::<PyResult<Vec<_>>>()?;
                PyTuple::new(py, l)?.into_any()
            }
            V::Tu(t) => {
                let d = PyDict::new(py);
                for (k, x) in &t.0 {
                    d.set_item(k.as_ref(), self.mot(x)?)?;
                }
                d.into_any()
            }
            V::Chung(x) => {
                let khoa = Arc::as_ptr(x);
                if let Some(da_co) = self.chung.get(&khoa) {
                    return Ok(da_co.clone());
                }
                let moi = self.mot(x)?;
                self.chung.insert(khoa, moi.clone());
                moi
            }
        })
    }
}

// ---------------------------------------------------------------- PageRead
fn chu(v: &Vat<'_>, ten: &str) -> PyResult<String> {
    Ok(v.getattr(ten)?.cast::<PyString>()?.to_str()?.to_string())
}

/// `getattr(v, ten, None)`
fn neu_co<'py>(v: &Vat<'py>, ten: &str) -> PyResult<Option<Vat<'py>>> {
    Ok(v.getattr_opt(ten)?.filter(|x| !x.is_none()))
}

/// extract.PageRead
pub fn trang(v: &Vat<'_>) -> PyResult<Trang> {
    let mut words = Vec::new();
    for w in crate::duyet(&v.getattr("words")?)? {
        let w = w?;
        let so = |k: &str| w.getattr(k)?.extract::<i64>();
        let o_conf = w.getattr("conf")?;
        let conf: f64 = o_conf.extract()?;
        if conf >= 0.0 && o_conf.is_instance_of::<PyInt>() {
            return Err(khong_chac(())); // sum() của Python cộng số nguyên xen số thực theo cách khác
        }
        words.push(TuOcr {
            conf,
            x: so("x")?,
            y: so("y")?,
            w: so("w")?,
            h: so("h")?,
        });
    }
    let offsets = crate::duyet(&v.getattr("offsets")?)?
        .map(|o| o?.extract())
        .collect::<PyResult<_>>()?;
    let alt = match neu_co(v, "alt")? {
        Some(a) => Some(Box::new(trang(&a)?)),
        None => None,
    };
    let focus = match neu_co(v, "text_focus")? {
        Some(s) => s.cast::<PyString>()?.to_str()?.to_string(),
        None => String::new(),
    };
    Ok(Trang {
        file: chu(v, "file")?,
        page: v.getattr("page")?.cast_exact::<PyInt>()?.extract()?,
        image: chu(v, "image")?,
        engine: chu(v, "engine")?,
        status: chu(v, "status")?,
        error: chu(v, "error")?,
        text: chu(v, "text")?,
        mean_conf: vao(&v.getattr("mean_conf")?)?,
        words,
        offsets,
        alt,
        text_focus: focus,
    })
}

pub fn cac_trang(v: &Vat<'_>) -> PyResult<Vec<Trang>> {
    crate::duyet(v)?.map(|x| trang(&x?)).collect()
}

/// Trang cho `parse_don_pages`: chỉ cần chữ; thiếu thuộc tính thì như getattr mặc định của bản Python.
pub fn trang_don(v: &Vat<'_>) -> PyResult<Trang> {
    let chu_hoac = |k: &str, md: &str| match v.getattr_opt(k)? {
        Some(x) => Ok::<_, PyErr>(x.cast::<PyString>()?.to_str()?.to_string()),
        None => Ok(md.to_string()),
    };
    let text = v.getattr("text")?;
    Ok(Trang {
        file: chu_hoac("file", "")?,
        page: match v.getattr_opt("page")? {
            Some(x) => x.cast_exact::<PyInt>()?.extract()?,
            None => 0,
        },
        status: chu_hoac("status", "ok")?,
        text: if text.is_none() {
            String::new()
        } else {
            text.cast::<PyString>()?.to_str()?.to_string()
        },
        ..Trang::default()
    })
}
