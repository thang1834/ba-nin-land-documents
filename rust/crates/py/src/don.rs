//! Đơn ĐKĐĐ và Thông báo kết quả (crates/don): scripts/loi_rust_tep.py gọi. Địa bàn, ngày hôm nay là tham số.

use std::borrow::Cow;

use ::don as dn;
use ::loi::Loi;
use dn::MacDinh;
use dn::so_tb;
use loi::gia::{Tu, V};
use pyo3::exceptions::PyTypeError;
use pyo3::prelude::*;
use pyo3::types::{PyBytes, PyDict, PyString};

use ::loi;

use crate::{Vat, gia};

/// File Word đã dựng, chưa nén: ghi ra bytes, dựng HTML, gộp.
#[pyclass(frozen)]
struct TaiLieu(dn::TaiLieu);

#[pymethods]
impl TaiLieu {
    /// `doc.save` → bytes
    fn ghi<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyBytes>> {
        let b = py.detach(|| self.0.ghi()).map_err(crate::loi)?;
        Ok(PyBytes::new(py, &b))
    }

    /// `html_don(doc, tieu_de, tu_in, phong)`
    #[pyo3(signature = (tieu_de="Đơn đăng ký đất đai", tu_in=false, phong=None))]
    fn html(&self, py: Python<'_>, tieu_de: &str, tu_in: bool, phong: Option<&str>) -> PyResult<String> {
        py.detach(|| dn::html_don(&self.0, tieu_de, tu_in, phong)).map_err(crate::loi)
    }
}

/// Mở file Word (bytes).
#[pyfunction]
fn docx_mo(tep: &[u8]) -> PyResult<TaiLieu> {
    Ok(TaiLieu(dn::TaiLieu::doc(tep).map_err(crate::loi)?))
}

/// dict Python khóa chuỗi.
fn tu(v: &Vat<'_>) -> PyResult<Tu> {
    match gia::vao(v)? {
        V::Tu(t) => Ok(t),
        _ => Err(PyTypeError::new_err("cần dict")),
    }
}

fn cac_tu(v: &Vat<'_>) -> PyResult<Vec<Tu>> {
    crate::duyet(v)?.map(|x| tu(&x?)).collect()
}

fn ngay(v: &Vat<'_>) -> PyResult<loi::ngay::Ngay> {
    gia::vao(v)?.ngay().ok_or_else(|| PyTypeError::new_err("cần date"))
}

fn mac_dinh(kinh_gui: &str, dia_danh: &str, hom_nay: &Vat<'_>) -> PyResult<MacDinh> {
    Ok(MacDinh {
        kinh_gui: kinh_gui.to_string(),
        dia_danh: dia_danh.to_string(),
        hom_nay: ngay(hom_nay)?,
    })
}

/// `tao_don(mau, d)`: `tep` nội dung mẫu Word, `ten_tep` tên mẫu (câu lỗi); chữ ký / ảnh thẻ là tham số riêng.
#[pyfunction]
#[allow(clippy::too_many_arguments)]
fn don_tao(
    tep: &[u8],
    ten_tep: &str,
    mau: &str,
    d: &Vat<'_>,
    kinh_gui: &str,
    dia_danh: &str,
    hom_nay: &Vat<'_>,
    chu_ky: Option<&[u8]>,
    anh_cccd: Vec<Bound<'_, PyBytes>>,
) -> PyResult<TaiLieu> {
    let anh: Vec<&[u8]> = anh_cccd.iter().map(|a| a.as_bytes()).collect();
    let md = mac_dinh(kinh_gui, dia_danh, hom_nay)?;
    let t = dn::tao_don(tep, ten_tep, mau, &tu(d)?, &md, chu_ky, &anh);
    Ok(TaiLieu(t.map_err(crate::loi)?))
}

/// `tao_thong_bao(mau, d, tb)`
#[pyfunction]
fn tb_tao(mau: &str, d: &Vat<'_>, tb: &Vat<'_>, kinh_gui: &str, dia_danh: &str, hom_nay: &Vat<'_>) -> PyResult<TaiLieu> {
    let md = mac_dinh(kinh_gui, dia_danh, hom_nay)?;
    let t = dn::tao_thong_bao(mau, &tu(d)?, &tu(tb)?, &md);
    Ok(TaiLieu(t.map_err(crate::loi)?))
}

/// `gop(docs)`
#[pyfunction]
fn tb_gop(py: Python<'_>, docs: Vec<Py<TaiLieu>>) -> PyResult<TaiLieu> {
    let ds: Vec<&dn::TaiLieu> = docs.iter().map(|d| &d.get().0).collect();
    Ok(TaiLieu(py.detach(|| dn::gop(&ds)).map_err(crate::loi)?))
}

#[pyfunction]
fn don_ten_file(mau: &str, d: &Vat<'_>) -> PyResult<String> {
    dn::chu::ten_file(mau, &tu(d)?).map_err(crate::loi)
}

#[pyfunction]
fn don_ten_file_tb(mau: &str, d: &Vat<'_>) -> PyResult<String> {
    dn::chu::ten_file_tb(mau, &tu(d)?).map_err(crate::loi)
}

#[pyfunction]
fn don_kinh_gui_tu(xa_moi: &str) -> String {
    dn::chu::kinh_gui_tu(xa_moi)
}

/// Chữ sau "Kính gửi:" sẵn trong một mẫu.
#[pyfunction]
fn don_kinh_gui_trong_mau(tep: &[u8]) -> PyResult<String> {
    let t = dn::TaiLieu::doc(tep).map_err(crate::loi)?;
    dn::don_word::kinh_gui_trong_mau(&t).map_err(crate::loi)
}

#[pyfunction]
fn don_dien_tich_in(v: &Vat<'_>) -> PyResult<String> {
    dn::chu::dien_tich(Some(&gia::vao(v)?)).map_err(crate::loi)
}

/// `thong_bao_kq.doc_so`: nội dung file sổ (None = chưa có file)
#[pyfunction]
fn tb_doc_so<'py>(py: Python<'py>, ten_file: &str, van_ban: Option<&str>) -> PyResult<Vec<Vat<'py>>> {
    let ds = so_tb::doc_so(ten_file, van_ban).map_err(crate::loi)?;
    ds.into_iter().map(|c| gia::ra(py, &V::Tu(c))).collect()
}

/// `thong_bao_kq.cap_so`
#[pyfunction]
#[pyo3(signature = (so_ds, cac_ma, ngay_tb, so_dau=None))]
fn tb_cap_so<'py>(
    so_ds: &Vat<'py>,
    cac_ma: Vec<String>,
    ngay_tb: &Vat<'py>,
    so_dau: Option<i64>,
) -> PyResult<(Bound<'py, PyDict>, Vec<Vat<'py>>, Vec<i64>)> {
    let py = so_ds.py();
    let kq = so_tb::cap_so(&cac_tu(so_ds)?, &cac_ma, ngay(ngay_tb)?, so_dau).map_err(crate::loi)?;
    let (out, mut moi) = (PyDict::new(py), Vec::new());
    for (ma, c, la_moi) in kq.muc {
        let c = gia::ra(py, &V::Tu(c))?;
        if la_moi {
            moi.push(c.clone());
        }
        out.set_item(ma, c)?;
    }
    Ok((out, moi, kq.bo_qua))
}

/// `thong_bao_kq.don_da_luu`: nội dung các don.json theo thứ tự đường dẫn
#[pyfunction]
fn tb_don_da_luu<'py>(py: Python<'py>, cac_file: Vec<String>) -> PyResult<Bound<'py, PyDict>> {
    let out = PyDict::new(py);
    for (k, r) in so_tb::don_da_luu(cac_file.iter().map(String::as_str)).map_err(crate::loi)? {
        out.set_item(k, gia::ra(py, &V::Tu(r))?)?;
    }
    Ok(out)
}

type DuLieuDon<'py> = Option<(String, Vat<'py>, String)>;

/// `thong_bao_kq.du_lieu_don`
#[pyfunction]
fn tb_du_lieu_don<'py>(r: &Vat<'py>) -> PyResult<DuLieuDon<'py>> {
    match so_tb::du_lieu_don(&tu(r)?).map_err(crate::loi)? {
        None => Ok(None),
        Some((mau, d, ngay)) => Ok(Some((mau, gia::ra(r.py(), &V::Tu(d))?, ngay))),
    }
}

/// Hàm Python tra(tờ, thửa) → mã loại đất.
fn tra_py(f: &Vat<'_>, to: &str, thua: &str) -> Result<String, Loi> {
    f.call1((to, thua))
        .and_then(|v| Ok(v.cast::<PyString>()?.to_str()?.to_string()))
        .map_err(|_| Loi::KhongChac("hàm tra Bước 1 lỗi"))
}

/// `thong_bao_kq.bu_o_trong`; → (số lấy từ Bước 1, dict sau khi điền)
#[pyfunction]
fn tb_bu_o_trong<'py>(t: &Vat<'py>, tra_loai: Option<&Vat<'py>>, bd: (Vat<'py>, Vat<'py>)) -> PyResult<(i64, Vat<'py>)> {
    let mut x = tu(t)?;
    let (a, b) = (gia::vao(&bd.0)?, gia::vao(&bd.1)?);
    let tra = tra_loai.map(|f| move |to: &str, thua: &str| tra_py(f, to, thua));
    let tra = tra.as_ref().map(|f| f as so_tb::Tra);
    let n = so_tb::bu_o_trong(&mut x, tra, (Some(&a), Some(&b))).map_err(crate::loi)?;
    Ok((i64::from(n), gia::ra(t.py(), &V::Tu(x))?))
}

/// `thong_bao_kq.du_lieu_dong`
#[pyfunction]
#[pyo3(signature = (dong, tra_loai=None))]
fn tb_du_lieu_dong<'py>(dong: &Vat<'py>, tra_loai: Option<&Vat<'py>>) -> PyResult<(&'static str, Vat<'py>, i64)> {
    let ds = cac_tu(dong)?;
    let ds: Vec<&Tu> = ds.iter().collect();
    let tra = tra_loai.map(|f| move |to: &str, thua: &str| tra_py(f, to, thua));
    let tra = tra.as_ref().map(|f| f as so_tb::Tra);
    let (mau, d, bu) = so_tb::du_lieu_dong(&ds, tra).map_err(crate::loi)?;
    Ok((mau, gia::ra(dong.py(), &V::Tu(d))?, bu))
}

type KetQuaXuat<'py> = (Option<(String, TaiLieu)>, Vec<Vat<'py>>, Vec<String>, Vat<'py>);

/// `thong_bao_kq.xuat` phần tính → ((tên file, tài liệu) | None, số mới cấp, dòng in, tóm tắt)
#[pyfunction]
#[allow(clippy::too_many_arguments)]
fn tb_xuat<'py>(
    rows: &Vat<'py>,
    bao_cao: &str,
    so_ds: &Vat<'py>,
    da_luu: &Bound<'py, PyDict>,
    ngay_tb: &Vat<'py>,
    so_dau: Option<i64>,
    tra_loai: &Vat<'py>,
    luc: &str,
    kinh_gui: &str,
    dia_danh: &str,
    hom_nay: &Vat<'py>,
) -> PyResult<KetQuaXuat<'py>> {
    let py = rows.py();
    let luu = |(k, v): (Vat<'py>, Vat<'py>)| Ok((k.cast::<PyString>()?.to_str()?.to_string(), tu(&v)?));
    let kq = dn::xuat(&dn::DauVao {
        rows: &cac_tu(rows)?,
        bao_cao,
        so_ds: &cac_tu(so_ds)?,
        da_luu: &da_luu.iter().map(luu).collect::<PyResult<Vec<_>>>()?,
        ngay: ngay(ngay_tb)?,
        so_dau,
        tra: &|to, thua| tra_py(tra_loai, to, thua),
        luc,
        md: &mac_dinh(kinh_gui, dia_danh, hom_nay)?,
    })
    .map_err(crate::loi)?;
    let cap = kq.cap.into_iter().map(|c| gia::ra(py, &V::Tu(c))).collect::<PyResult<_>>()?;
    let tep = kq.tep.map(|(ten, t)| (ten, TaiLieu(t)));
    Ok((tep, cap, kq.dong, gia::ra(py, &V::Tu(kq.tom_tat))?))
}

#[pyfunction]
fn tb_ten_file(bao_cao: &str) -> Cow<'_, str> {
    Cow::Owned(so_tb::ten_file(bao_cao))
}

pub fn dang_ky(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<TaiLieu>()?;
    macro_rules! ham {
        ($($ten:ident),* $(,)?) => { $(m.add_function(wrap_pyfunction!($ten, m)?)?;)* };
    }
    ham!(
        docx_mo,
        don_tao,
        don_ten_file,
        don_ten_file_tb,
        don_kinh_gui_tu,
        don_kinh_gui_trong_mau,
        don_dien_tich_in,
        tb_tao,
        tb_gop,
        tb_doc_so,
        tb_cap_so,
        tb_don_da_luu,
        tb_du_lieu_don,
        tb_bu_o_trong,
        tb_du_lieu_dong,
        tb_xuat,
        tb_ten_file,
    );
    Ok(())
}
