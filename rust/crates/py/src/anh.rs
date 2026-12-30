//! Phần ảnh (`crates/anh`) và OCR (`crates/ocr`) của `banin_loi` — GĐ5. Bên Python chọn bản ở scripts/anh_rust.py (BANIN_ANH_RUST) và
//! scripts/ocr_rust.py (BANIN_OCR_RUST).
//!
//! Ảnh vào là điểm ảnh đã giải nén (bytes liền hàng nối hàng + rộng, cao): bên Python giải nén bằng OpenCV / Pillow (libjpeg-turbo) như
//! bản Python, vì bộ giải nén JPEG thuần Rust khác libjpeg-turbo. Ảnh thẻ / trang theo BGR như mảng OpenCV, trừ `anh_nan` (RGB của PIL).
//! Không chắc trùng bản Python → `KhongChac`. Mọi hàm nhả GIL khi tính.

use std::sync::{Mutex, OnceLock};

use ::anh as a;
use ::ocr as o;
use pyo3::exceptions::PyRuntimeError;
use pyo3::prelude::*;
use pyo3::types::PyBytes;

use crate::KhongChac;

type Tu = [[f64; 2]; 4];

fn mat(d: &[u8], w: usize, h: usize, c: usize) -> PyResult<a::M8> {
    a::tu_byte(d.to_vec(), w, h, c).map_err(|_| KhongChac::new_err("ảnh sai cỡ"))
}

/// Tính không giữ GIL; bản Rust panic (đọc ngoài mảng trên ảnh lạ…) → `KhongChac` để bên Python nhường bản Python — PanicException
/// của PyO3 là BaseException, `except Exception` của scripts/anh_rust.py và trung_tam/tiep_nhan.py không bắt được.
pub(crate) fn tinh<T: Send>(py: Python<'_>, f: impl FnOnce() -> T + Send) -> PyResult<T> {
    py.detach(|| std::panic::catch_unwind(std::panic::AssertUnwindSafe(f)))
        .map_err(|_| KhongChac::new_err("bản Rust hỏng giữa chừng"))
}

/// Góc 0–1 như `nan.kiem_goc` trả (máy chủ chỉ nắn theo góc đã kiểm). Góc khác (NaN, vô cực, ngoài ảnh — 1e6 làm ảnh ra cỡ hàng tỉ tỉ
/// điểm, cấp phát hỏng thì cả tiến trình dừng, không bắt được) → `KhongChac`: bản Python làm (và báo lỗi của nó).
fn goc4(goc: Vec<[f64; 2]>) -> PyResult<Tu> {
    let g = <Tu>::try_from(goc).map_err(|_| KhongChac::new_err("cần 4 góc"))?;
    if g.iter().flatten().all(|v| (0.0..=1.0).contains(v)) {
        Ok(g)
    } else {
        Err(KhongChac::new_err("góc ngoài ảnh"))
    }
}

/// `cat_giay.goc_tu_do` (ảnh BGR đã giải nén): [[x, y] × 4] 0–1 hoặc None.
#[pyfunction]
fn anh_goc_tu_do(py: Python<'_>, bgr: &[u8], w: usize, h: usize, gt: bool) -> PyResult<Option<Vec<[f64; 2]>>> {
    let m = mat(bgr, w, h, 3)?;
    if a::goc_tu_do_nhuong(&m, gt) {
        return Err(KhongChac::new_err("ảnh dải hẹp"));
    }
    Ok(tinh(py, || a::goc_tu_do(&m, gt))?.map(|g| g.to_vec()))
}

/// `cccd.xoay_the` (ảnh thẻ BGR): 0 / 90 / 180 / 270; KhongChac khi chiều thẻ dựa vào vị trí mã QR không giải được.
#[pyfunction]
fn anh_xoay_the(py: Python<'_>, bgr: &[u8], w: usize, h: usize) -> PyResult<u32> {
    let m = mat(bgr, w, h, 3)?;
    tinh(py, || a::xoay_the(&m))?.ok_or_else(|| KhongChac::new_err("chiều thẻ dựa vào mã QR không giải được"))
}

/// `cccd.lam_ro_the` (ảnh thẻ BGR) → bytes BGR cùng cỡ.
#[pyfunction]
fn anh_lam_ro_the<'py>(py: Python<'py>, bgr: &[u8], w: usize, h: usize) -> PyResult<Bound<'py, PyBytes>> {
    let m = mat(bgr, w, h, 3)?;
    let r = tinh(py, || a::lam_ro_the(&m))?;
    Ok(PyBytes::new(py, &r.d))
}

/// `cccd.doc_qr` một ảnh BGR: chuỗi QR CCCD hoặc None.
#[pyfunction]
fn anh_doc_qr(py: Python<'_>, bgr: &[u8], w: usize, h: usize) -> PyResult<Option<String>> {
    let m = mat(bgr, w, h, 3)?;
    tinh(py, || a::doc_qr(&m))
}

/// `nan.nan` (ảnh RGB 3 kênh) → (bytes RGB, rộng, cao); KhongChac khi vùng quá hẹp (bản Python ném câu lỗi của nó).
#[pyfunction]
fn anh_nan<'py>(py: Python<'py>, rgb: &[u8], w: usize, h: usize, goc: Vec<[f64; 2]>) -> PyResult<(Bound<'py, PyBytes>, usize, usize)> {
    let m = mat(rgb, w, h, 3)?;
    let g = goc4(goc)?;
    let r = tinh(py, || a::nan(&m, &g))?.ok_or_else(|| KhongChac::new_err("vùng nắn quá hẹp"))?;
    Ok((PyBytes::new(py, &r.d), r.w, r.h))
}

/// `Image.thumbnail((canh, canh))` (ảnh 3 kênh) → (bytes, rộng, cao).
#[pyfunction]
fn anh_thumbnail<'py>(py: Python<'py>, rgb: &[u8], w: usize, h: usize, canh: usize) -> PyResult<(Bound<'py, PyBytes>, usize, usize)> {
    let m = mat(rgb, w, h, 3)?;
    let r = tinh(py, || a::thumbnail(&m, canh))?;
    Ok((PyBytes::new(py, &r.d), r.w, r.h))
}

/// = scripts/config.py MAY_CHU_DIEM_ANH_TOI_DA: ảnh khai quá ngần này điểm thì không giải nén (`anh_do_anh_tep` → KhongChac).
const DIEM_ANH_TOI_DA: u64 = 60_000_000;

/// Số đo mờ / tối của ảnh gửi lên (`may_chu.anh.do_anh`) như tuyến gửi trang bản Rust sẽ tính (GĐ C của *Đẩy xử lý ảnh sang máy thợ*):
/// giải BYTE GỐC bằng bộ giải của crate `anh` (`pil::mo`, xoay theo EXIF) — không qua `chuan_hoa_anh` của Python — → (nét, sáng, rộng,
/// cao). Chỉ để so nhãn (TRUNG_TAM_ANH_SO có `nhan`, trung_tam/tiep_nhan.so_nhan_nen). Ảnh không giải được hay khai quá
/// DIEM_ANH_TOI_DA điểm (xét trước khi giải nén) → KhongChac.
#[pyfunction]
fn anh_do_anh_tep(py: Python<'_>, du_lieu: &[u8]) -> PyResult<(f64, f64, usize, usize)> {
    tinh(py, || {
        let m = a::pil::mo_toi_da(du_lieu, DIEM_ANH_TOI_DA).ok()?;
        let (net, sang) = a::pil::do_anh(&m);
        Some((net, sang, m.w, m.h))
    })?
    .ok_or_else(|| KhongChac::new_err("không giải được ảnh"))
}

// ---------------------------------------------------------------- OCR

/// Một máy đọc mỗi tiến trình (như `toa_do._engine`): nạp lần đầu gọi `ocr_nap`, giữ suốt tiến trình kể cả khi giao diện nạp lại code.
static MAY: OnceLock<Mutex<o::MayDoc>> = OnceLock::new();

/// Máy đọc đã nạp; chưa `ocr_nap` → RuntimeError.
pub(crate) fn may() -> PyResult<&'static Mutex<o::MayDoc>> {
    MAY.get().ok_or_else(|| PyRuntimeError::new_err("chưa nạp mô hình OCR"))
}

fn loi_ocr(e: o::Loi) -> PyErr {
    PyRuntimeError::new_err(e.0)
}

/// Nạp onnxruntime (`ort`: thư viện tuyệt đối) + ba mô hình của `mo_hinh`; may 'cpu' / 'cuda' / 'dml'. Đã nạp rồi thì giữ máy cũ (tham
/// số mới bỏ qua). → `toa_do.reader_machine()` của máy đang dùng. Nạp lỗi → RuntimeError.
#[pyfunction]
#[pyo3(signature = (ort, mo_hinh, may, luong, cuda=None, cudnn=None))]
fn ocr_nap(
    py: Python<'_>,
    ort: std::path::PathBuf,
    mo_hinh: std::path::PathBuf,
    may: &str,
    luong: usize,
    cuda: Option<std::path::PathBuf>,
    cudnn: Option<std::path::PathBuf>,
) -> PyResult<String> {
    if let Some(m) = MAY.get() {
        return Ok(m.lock().map_err(|_| PyRuntimeError::new_err("máy OCR hỏng"))?.may_doc());
    }
    let may = match may {
        "cuda" => o::May::Cuda,
        "dml" => o::May::Dml,
        _ => o::May::Cpu,
    };
    let ch = o::CauHinh {
        ort,
        mo_hinh,
        may,
        luong,
        cuda,
        cudnn,
    };
    let moi = py.detach(|| o::MayDoc::nap(&ch)).map_err(loi_ocr)?;
    let m = MAY.get_or_init(|| Mutex::new(moi));
    Ok(m.lock().map_err(|_| PyRuntimeError::new_err("máy OCR hỏng"))?.may_doc())
}

/// `toa_do.row_frames` trên ảnh RGB (đã xoay đúng hướng, chưa thu nhỏ): [(chữ, x0, y0, x1, y1, điểm)]. Chưa `ocr_nap` → RuntimeError.
#[pyfunction]
fn ocr_khung_dong(py: Python<'_>, rgb: &[u8], w: usize, h: usize) -> PyResult<Vec<o::DongKhung>> {
    let m = may()?;
    let anh = o::Anh::moi(w, h, rgb.to_vec()).map_err(|_| KhongChac::new_err("ảnh sai cỡ"))?;
    tinh(py, || {
        let mut may = m.lock().map_err(|_| o::Loi("máy OCR hỏng".into()))?;
        may.khung_dong(&anh)
    })?
    .map_err(loi_ocr)
}

pub fn dang_ky(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(anh_goc_tu_do, m)?)?;
    m.add_function(wrap_pyfunction!(anh_xoay_the, m)?)?;
    m.add_function(wrap_pyfunction!(anh_lam_ro_the, m)?)?;
    m.add_function(wrap_pyfunction!(anh_doc_qr, m)?)?;
    m.add_function(wrap_pyfunction!(anh_nan, m)?)?;
    m.add_function(wrap_pyfunction!(anh_thumbnail, m)?)?;
    m.add_function(wrap_pyfunction!(anh_do_anh_tep, m)?)?;
    m.add_function(wrap_pyfunction!(ocr_nap, m)?)?;
    m.add_function(wrap_pyfunction!(ocr_khung_dong, m)?)?;
    Ok(())
}
