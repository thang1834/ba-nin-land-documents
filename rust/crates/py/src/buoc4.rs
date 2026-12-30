//! Bước 4 (`crates/loi` `buoc4`, `toa_do`) của `banin_loi` — GĐ5. Bên Python chọn bản ở scripts/buoc4_rust.py (BANIN_BUOC4_RUST).

use ::loi as lo;
use lo::Loi;
use lo::dong::{DiaBan, HaiCap};
use lo::gia::V;
use pyo3::prelude::*;
use pyo3::types::{PyList, PyString, PyTuple};

use crate::{Vat, bang_quy_doi, gia, loi, nam_nay};

/// `_doc_ho_so` của Bước 4. tai_lieu: [(loại "GCN" / "GT", tên file, [PageRead…]), …] theo thứ tự đọc; ma_xa, hai_cap: hàm của
/// ocr.dia_chi; bang: bảng quy đổi tờ; don_vi: thôn / tổ của phiên. → (người, thẻ không có số, GCN hoặc None, dòng, vấn đề).
#[pyfunction]
#[pyo3(signature = (ma, tai_lieu, files, id_dau, bao_gop, ma_xa, hai_cap, bang, don_vi=None))]
#[allow(clippy::too_many_arguments, clippy::type_complexity)]
fn buoc4_doc_ho_so<'py>(
    ma: &str,
    tai_lieu: &Vat<'py>,
    files: &Vat<'py>,
    id_dau: i64,
    bao_gop: bool,
    ma_xa: &Vat<'py>,
    hai_cap: &Vat<'py>,
    bang: &Vat<'py>,
    don_vi: Option<&str>,
) -> PyResult<(Vat<'py>, Vat<'py>, Vat<'py>, Vat<'py>, Vec<String>)> {
    let py = files.py();
    let mut ds = Vec::new();
    for x in tai_lieu.cast_exact::<PyList>()?.iter() {
        let bo = x.cast_exact::<PyTuple>()?;
        let loai: String = bo.get_item(0)?.cast_exact::<PyString>()?.to_str()?.to_string();
        ds.push(lo::buoc4::TaiLieu {
            gt: loai == "GT",
            file: bo.get_item(1)?.cast_exact::<PyString>()?.to_str()?.to_string(),
            trang: gia::cac_trang(&bo.get_item(2)?)?,
        });
    }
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
    let kq = lo::buoc4::doc_ho_so(ma, &ds, &gia::vao(files)?, id_dau, bao_gop, nam_nay(py)?, &db).map_err(loi)?;
    let cert = match &kq.cert {
        Some(c) => gia::ra(py, c)?,
        None => py.None().into_bound(py),
    };
    Ok((
        gia::ra(py, &V::Ds(kq.nguoi))?,
        gia::ra(py, &V::Ds(kq.le))?,
        cert,
        gia::ra(py, &V::Ds(kq.rows))?,
        kq.issues,
    ))
}

/// `toa_do.find_frame(cot, gia_tri, khung)`
#[pyfunction]
fn buoc4_tim_khung<'py>(cot: &str, gia_tri: &Vat<'py>, khung: &Vat<'py>) -> PyResult<Vat<'py>> {
    let py = khung.py();
    match lo::toa_do::tim_khung(cot, &gia::vao(gia_tri)?, &gia::vao(khung)?).map_err(loi)? {
        Some(b) => gia::ra(py, &b),
        None => Ok(py.None().into_bound(py)),
    }
}

/// Phần dòng của `toa_do.assign_frames`: rows (danh sách dòng), trang (list(dict trang.items()): ((file, trang), (loại, khung))), cot_bo →
/// `_fields_src` mới của từng dòng.
#[pyfunction]
fn buoc4_gan_o<'py>(rows: &Vat<'py>, trang: &Vat<'py>, cot_bo: Vec<String>) -> PyResult<Vat<'py>> {
    let rows = gia::vao_ds(rows)?;
    let cac = gia::vao_ds(trang)?;
    let mut tk = Vec::with_capacity(cac.len());
    for t in &cac {
        let (V::Bo(kv) | V::Ds(kv)) = t.that() else {
            return Err(crate::khong_chac(()));
        };
        let [k, v] = kv.as_slice() else { return Err(crate::khong_chac(())) };
        let (V::Bo(k) | V::Ds(k), V::Bo(v) | V::Ds(v)) = (k.that(), v.that()) else {
            return Err(crate::khong_chac(()));
        };
        let ([file, page], [loai, khung]) = (k.as_slice(), v.as_slice()) else {
            return Err(crate::khong_chac(()));
        };
        tk.push(lo::toa_do::TrangKhung { file, page, loai, khung });
    }
    let ra = lo::toa_do::gan_o(&rows, &tk, &cot_bo).map_err(loi)?;
    gia::ra(trang.py(), &V::Ds(ra))
}

pub fn dang_ky(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(buoc4_doc_ho_so, m)?)?;
    m.add_function(wrap_pyfunction!(buoc4_tim_khung, m)?)?;
    m.add_function(wrap_pyfunction!(buoc4_gan_o, m)?)?;
    Ok(())
}
