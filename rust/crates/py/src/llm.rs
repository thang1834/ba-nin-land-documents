//! OCR bằng LLM (`crates/llm_ocr`) của `banin_loi` — GĐ5. Bên Python chọn bản ở scripts/llm_rust.py (BANIN_LLM_RUST).
//!
//! Nhà cung cấp vào là bộ (name, kind, base_url, model, khóa) bên Python đã lọc bằng `available_providers` (khóa đọc từ biến môi
//! trường / .secrets như bản Python). Ảnh do bên Python dựng (Pillow, `_image_payload`) qua hàm gọi lại `anh(max_side)`, ngủ thử lại
//! qua `ngu(giây)` (time.sleep của llm_ocr). Gửi / chờ không giữ GIL. Dạng bản Rust không chắc → `KhongChac` (bên Python gọi lại bản
//! Python); lỗi của hàm gọi lại ném tiếp nguyên lỗi.

use ::llm_ocr as l;
use pyo3::prelude::*;
use pyo3::types::PyDict;

use crate::KhongChac;

type Nha = (String, String, String, String, Option<String>);

/// kind: transcribe chỉ nhận 'openai' / 'gemini' (Python: KeyError ở CALLERS); thu_model / kiem_ket_noi coi kind khác 'gemini' là
/// endpoint OpenAI như bản Python.
fn cac_nha(ds: Vec<Nha>, chat: bool) -> PyResult<Vec<l::NhaCoKhoa>> {
    ds.into_iter()
        .map(|(ten, kind, goc, model, khoa)| {
            let loai = match kind.as_str() {
                "gemini" => l::Loai::Gemini,
                "openai" => l::Loai::OpenAi,
                _ if chat => return Err(KhongChac::new_err("kind lạ")),
                _ => l::Loai::OpenAi,
            };
            Ok(l::NhaCoKhoa {
                nha: l::NhaCungCap {
                    ten,
                    loai,
                    goc,
                    bien_khoa: Vec::new(),
                    model,
                },
                khoa,
            })
        })
        .collect()
}

fn khong_chac(k: l::KhongChac) -> PyErr {
    KhongChac::new_err(k.0)
}

/// Không giữ GIL; panic → `KhongChac`.
fn tinh<T: Send>(py: Python<'_>, f: impl FnOnce() -> PyResult<T> + Send) -> PyResult<T> {
    py.detach(|| std::panic::catch_unwind(std::panic::AssertUnwindSafe(f)))
        .map_err(|_| KhongChac::new_err("bản Rust hỏng giữa chừng"))?
}

struct AnhPy(Py<PyAny>);

impl l::NguonAnh for AnhPy {
    type Loi = PyErr;
    fn anh(&mut self, max_side: Option<u32>) -> PyResult<String> {
        Python::attach(|py| self.0.call1(py, (max_side,))?.extract::<String>(py))
    }
}

/// `llm_ocr.transcribe` → (text, 'tên:model', []) hoặc (None, lý do, các lý do cho `log`).
#[pyfunction]
#[pyo3(signature = (nha, anh, ngu, prompt, max_side, cho, canh_thu_lai, cho_thu_lai))]
#[allow(clippy::too_many_arguments)]
fn llm_doc_trang(
    py: Python<'_>,
    nha: Vec<Nha>,
    anh: Py<PyAny>,
    ngu: Py<PyAny>,
    prompt: Option<String>,
    max_side: Option<u32>,
    cho: f64,
    canh_thu_lai: u32,
    cho_thu_lai: Vec<f64>,
) -> PyResult<(Option<String>, String, Vec<String>)> {
    let ds = cac_nha(nha, true)?;
    let tc = l::TuyChon {
        prompt,
        max_side,
        cho,
        canh_thu_lai,
        cho_thu_lai,
        he_thong: false, // config.LLM_NHO_DEM_PROMPT bật: scripts/llm_rust.py để bản Python làm
    };
    let kq = tinh(py, move || {
        let mut nguon = AnhPy(anh);
        let mut ngu = |s: f64| Python::attach(|py| ngu.call1(py, (s,)).map(|_| ()));
        l::doc_trang(&ds, &mut nguon, &tc, &l::GuiHttp, &mut ngu).map_err(|e| match e {
            l::LoiDoc::Ngoai(e) => e,
            l::LoiDoc::KhongChac(k) => khong_chac(k),
        })
    })?;
    Ok(match kq {
        l::KetQua::Doc { chu, nguon } => (Some(chu), nguon, Vec::new()),
        l::KetQua::Khong { ly_do, cac_ly_do } => (None, ly_do, cac_ly_do),
    })
}

/// `llm_ocr.thu_model` → (đạt, loại lỗi, tên nhà cung cấp hoặc lý do).
#[pyfunction]
fn llm_thu_model(py: Python<'_>, nha: Vec<Nha>, cho: f64) -> PyResult<(bool, String, String)> {
    let ds = cac_nha(nha, false)?;
    let kq = tinh(py, move || l::thu_model(&ds, cho, &l::GuiHttp).map_err(khong_chac))?;
    Ok(match kq {
        l::KetQuaThu::Dat(ten) => (true, String::new(), ten),
        l::KetQuaThu::Khong { loai, ly_do } => (false, loai.to_string(), ly_do),
    })
}

/// `llm_ocr.kiem_ket_noi` (danh sách không rỗng) → (được, lý do).
#[pyfunction]
fn llm_kiem_ket_noi(py: Python<'_>, nha: Vec<Nha>, cho: f64) -> PyResult<(bool, String)> {
    let ds = cac_nha(nha, false)?;
    tinh(py, move || l::kiem_ket_noi(&ds, &[], cho, &l::GuiHttp).map_err(khong_chac))
}

/// `llm_ocr.thong_diep_loi`
#[pyfunction]
fn llm_thong_diep_loi(body: &str) -> PyResult<(String, String)> {
    l::thong_diep_loi(body).map_err(khong_chac)
}

/// `llm_ocr.nguyen_nhan`
#[pyfunction]
fn llm_nguyen_nhan(err: &str) -> &'static str {
    l::nguyen_nhan(err)
}

/// `llm_ocr.mo_ta_nguyen_nhan`
#[pyfunction]
fn llm_mo_ta_nguyen_nhan(khoa: &str, loi: Vec<String>) -> PyResult<String> {
    l::mo_ta_nguyen_nhan(khoa, &loi).map_err(khong_chac)
}

/// `llm_ocr._gon`
#[pyfunction]
fn llm_gon(s: &str, n: usize) -> String {
    l::gon(s, n)
}

/// Hằng của bản Rust (câu lệnh, bảng nguyên nhân, nhà cung cấp mặc định…) để pytest so với llm_ocr.py / config.py.
#[pyfunction]
fn llm_hang(py: Python<'_>) -> PyResult<Bound<'_, PyDict>> {
    let d = PyDict::new(py);
    d.set_item("PROMPT", l::PROMPT)?;
    d.set_item("PROMPT_GOC", l::PROMPT_GOC)?;
    d.set_item("PROMPT_VIET_TAY", l::PROMPT_VIET_TAY)?;
    d.set_item("PROMPT_THU", l::PROMPT_THU)?;
    d.set_item("KHONG_KHOA", l::KHONG_KHOA)?;
    d.set_item("NGUYEN_NHAN", l::NGUYEN_NHAN.to_vec())?;
    d.set_item("QUA_TAI", l::QUA_TAI.to_vec())?;
    d.set_item("LOI_DUNG_SOM", l::LOI_DUNG_SOM.to_vec())?;
    let td = l::TuyChon::default();
    d.set_item("RETRY_WAIT", td.cho_thu_lai)?;
    d.set_item("LLM_TIMEOUT", td.cho)?;
    d.set_item("LLM_RETRY_MAX_SIDE", td.canh_thu_lai)?;
    d.set_item("LLM_MAX_SIDE", l::anh::LLM_MAX_SIDE)?;
    let nha: Vec<_> = l::nha_mac_dinh()
        .into_iter()
        .map(|n| {
            let kind = match n.loai {
                l::Loai::OpenAi => "openai",
                l::Loai::Gemini => "gemini",
            };
            (n.ten, kind, n.goc, n.bien_khoa, n.model)
        })
        .collect();
    d.set_item("LLM_PROVIDERS", nha)?;
    Ok(d)
}

pub fn dang_ky(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(llm_doc_trang, m)?)?;
    m.add_function(wrap_pyfunction!(llm_thu_model, m)?)?;
    m.add_function(wrap_pyfunction!(llm_kiem_ket_noi, m)?)?;
    m.add_function(wrap_pyfunction!(llm_thong_diep_loi, m)?)?;
    m.add_function(wrap_pyfunction!(llm_nguyen_nhan, m)?)?;
    m.add_function(wrap_pyfunction!(llm_mo_ta_nguyen_nhan, m)?)?;
    m.add_function(wrap_pyfunction!(llm_gon, m)?)?;
    m.add_function(wrap_pyfunction!(llm_hang, m)?)?;
    Ok(())
}
