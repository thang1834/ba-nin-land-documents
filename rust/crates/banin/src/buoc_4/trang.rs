//! Đọc mọi trang của một PDF như `extract.read_pdf` (engine 'llm', Tesseract tắt): dựng ảnh trang (`pdf.rs`) ghi PNG vào thư mục tạm của
//! hồ sơ (`<tên>_p<n>.png` — JSON chỉ giữ tên), lớp chữ ≥ 40 ký tự thì 'text-layer', còn lại gửi LLM (`llm_ocr::doc_trang`) —
//! `config.LLM_PAGE_WORKERS` trang của một file cùng lúc —, mỗi trang: hỏi hướng (PROMPT_GOC, ảnh 600 px), đọc, trang có dòng ngày ký /
//! vào sổ thì đọc lại dòng viết tay (PROMPT_VIET_TAY) — chỉ file GCN (`doc_lai_viet_tay`, 28/11/2026: thẻ CCCD có nhãn "Ngày, tháng, năm
//! sinh", trước đây trang GT nào cũng bị gửi thêm một lần vô ích). Câu log từng trang như `llm_page`.
//!
//! Lớp chữ (`text_layer` = pypdf `extract_text`) chưa có bản Rust: PDF mà pdfium thấy có chữ thì hỏi trợ thủ Python
//! `scripts/ocr/lop_chu.py` (bản Python chính `text_layer`); không chạy được → lỗi của PDF (nơi gọi đã nhường trước khi ghi gì nếu biết
//! trước — xem `don_vi.rs`).

use std::io::Write;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::sync::{LazyLock, Mutex};
use std::time::Instant;

use cau_hinh::json::Tu as JTu;
use llm_ocr::anh::{LoiAnh, anh_gui_rgb};
use llm_ocr::{
    GuiHttp, KetQua, LoiDoc, NguonAnh, NhaCoKhoa, PROMPT_GOC, PROMPT_VIET_TAY, TuyChon, doc_trang_dem, mo_ta_nguyen_nhan, nguyen_nhan,
};
use loi::chu::{fold, nfc};
use loi::gia::V;
use loi::trang::Trang;
use regex::Regex;

use super::{pdf, so_llm};

/// `config.LLM_PAGE_WORKERS`
pub const LLM_PAGE_WORKERS: usize = 4;
/// `config.LLM_TIMEOUT`
pub const LLM_TIMEOUT: f64 = 75.0;
/// `config.LLM_RETRY_MAX_SIDE`
pub const LLM_RETRY_MAX_SIDE: u32 = 1400;
/// `config.LLM_MAX_SIDE_GT` (0 = `LLM_MAX_SIDE` của crate llm_ocr): cạnh dài ảnh gửi model cho file GT
pub const LLM_MAX_SIDE_GT: u32 = 1400;

/// Một trang đã đọc: dữ liệu cho đọc trường + mục `pages` của JSON hồ sơ.
pub struct TrangDoc {
    pub pr: Trang,
    pub rotation: i64,
}

/// Lỗi làm hồ sơ hỏng (bản Python ném ngoại lệ): (tên loại lỗi Python, câu).
#[derive(Debug, Clone)]
pub struct LoiHoSo(pub String, pub String);

/// Môi trường gọi LLM của một lượt.
pub struct Llm {
    pub ds: Vec<NhaCoKhoa>,
    /// Python của dự án cho trợ thủ lớp chữ
    pub python: PathBuf,
    pub goc_du_an: PathBuf,
}

/// In một dòng log ngay (nhiều luồng: cả dòng một lần).
pub fn in_dong(s: &str) {
    static KHOA: Mutex<()> = Mutex::new(());
    let _k = KHOA.lock();
    let mut o = std::io::stdout().lock();
    let _ = writeln!(o, "{s}");
    let _ = o.flush();
}

#[allow(clippy::expect_used)] // mẫu viết sẵn, test chạy qua
static NGAY_KY: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"ng[a-z]y[\s.:,]*\S{0,4}[\s.:,]*th[a-z]{1,3}ng[\s.:,]*\S{0,4}[\s.:,]*n[a-z]m").expect("mẫu"));

/// `extract._co_dong_viet_tay`
fn co_dong_viet_tay(text: &str) -> bool {
    let ft = fold(text);
    NGAY_KY.is_match(&ft) || ft.contains("vao so")
}

/// `ROT_ANSWER_RE.search(...)` → góc
fn goc_tra_loi(s: &str) -> i64 {
    let b = s.as_bytes();
    let mut i = 0;
    while i < b.len() {
        if b.get(i).is_some_and(u8::is_ascii_digit) && (i == 0 || !b.get(i - 1).is_some_and(u8::is_ascii_digit)) {
            // (0|90|180|270): thử theo thứ tự nhánh của re
            for (g, v) in [("0", 0), ("90", 90), ("180", 180), ("270", 270)] {
                if b.get(i..i + g.len()) == Some(g.as_bytes()) && !b.get(i + g.len()).is_some_and(u8::is_ascii_digit) {
                    return v % 360;
                }
            }
        }
        i += 1;
    }
    0
}

/// Ảnh trang lưu thô (RGB liền nhau) ở thư mục tạm: bản Python ghi PNG rồi đọc lại — cùng điểm ảnh, bỏ nén / giải nén PNG.
struct NguonTho<'a> {
    tep: &'a Path,
    w: u32,
    h: u32,
    xoay: i32,
}

impl NguonAnh for NguonTho<'_> {
    type Loi = LoiAnh;

    fn anh(&mut self, max_side: Option<u32>) -> Result<String, LoiAnh> {
        let b = std::fs::read(self.tep).map_err(|_| LoiAnh("không mở được ảnh"))?;
        let img = image::RgbImage::from_raw(self.w, self.h, b).ok_or(LoiAnh("ảnh hỏng"))?;
        anh_gui_rgb(img, self.xoay, max_side)
    }
}

fn tuy_chon(prompt: Option<&str>, max_side: Option<u32>) -> TuyChon {
    TuyChon {
        prompt: prompt.map(str::to_string),
        max_side,
        cho: LLM_TIMEOUT,
        canh_thu_lai: LLM_RETRY_MAX_SIDE,
        ..TuyChon::default()
    }
}

/// `llm_ocr.transcribe(path, rotation, prompt, max_side)` → (chữ | None, nguồn | lý do). `so`: sổ đếm lời gọi model của hồ sơ
/// (`so_llm` — mọi yêu cầu đã gửi, ở mọi luồng trang).
fn transcribe(
    llm: &Llm,
    anh: &AnhTam,
    xoay: i64,
    prompt: Option<&str>,
    max_side: Option<u32>,
    so: &Mutex<JTu>,
) -> Result<(Option<String>, String), LoiHoSo> {
    let mut nguon = NguonTho {
        tep: &anh.tep,
        w: anh.w,
        h: anh.h,
        xoay: i32::try_from(xoay).unwrap_or(0),
    };
    let mut ngu = |s: f64| {
        std::thread::sleep(std::time::Duration::from_secs_f64(s.max(0.0)));
        Ok(())
    };
    let mut ghi = |g| {
        if let Ok(mut s) = so.lock() {
            so_llm::ghi_goi(&mut s, &g);
        }
    };
    match doc_trang_dem(&llm.ds, &mut nguon, &tuy_chon(prompt, max_side), &GuiHttp, &mut ngu, &mut ghi) {
        Ok(KetQua::Doc { chu, nguon }) => Ok((Some(chu), nguon)),
        Ok(KetQua::Khong { ly_do, .. }) => Ok((None, ly_do)),
        Err(LoiDoc::Ngoai(e)) => Err(LoiHoSo("OSError".into(), e.to_string())),
        Err(LoiDoc::KhongChac(_)) => Err(LoiHoSo(
            "KhongChac".into(),
            "trả lời LLM dạng bản Rust chưa chắc đọc như bản Python".into(),
        )),
    }
}

/// Trang LLM đọc được (chuyển được giữa luồng)
/// Kết quả một trang gửi LLM: (trang | None, lý do)
type KqTrang = Result<(Option<TrangLlm>, String), LoiHoSo>;

struct TrangLlm {
    text: String,
    focus: String,
    how: String,
    rot: i64,
}

/// `extract.llm_page` → (trang | None, lý do)
fn llm_page(
    llm: &Llm,
    anh: &AnhTam,
    ten_file: &str,
    so_trang: i64,
    doc_lai_viet_tay: bool,
    max_side: Option<u32>,
    so: &Mutex<JTu>,
) -> Result<(Option<TrangLlm>, String), LoiHoSo> {
    let t0 = Instant::now();
    // detect_rotation(ROTATE_DETECT='llm'): lỗi bất kỳ → 0
    let rot = match transcribe(llm, anh, 0, Some(PROMPT_GOC), Some(600), so) {
        Ok((Some(t), _)) => goc_tra_loi(t.trim()),
        _ => 0,
    };
    let (text, how) = transcribe(llm, anh, rot, None, max_side, so)?;
    let Some(text) = text else {
        let mo_ta = mo_ta_nguyen_nhan(nguyen_nhan(&how), std::slice::from_ref(&how)).unwrap_or_else(|_| how.clone());
        in_dong(&format!(
            "   · {ten_file} trang {so_trang}: {:.1}s ✗ LLM không đọc được — {mo_ta}",
            t0.elapsed().as_secs_f64()
        ));
        return Ok((None, how));
    };
    let text = nfc(&text.replace('\r', ""));
    let mut focus = String::new();
    if doc_lai_viet_tay && co_dong_viet_tay(&text) {
        let (t2, _) = transcribe(llm, anh, rot, Some(PROMPT_VIET_TAY), max_side, so)?;
        focus = nfc(&t2.unwrap_or_default().replace('\r', ""));
    }
    in_dong(&format!(
        "   · {ten_file} trang {so_trang}: {:.1}s {how}{}{}",
        t0.elapsed().as_secs_f64(),
        if rot != 0 { format!(", xoay {rot}°") } else { String::new() },
        if focus.is_empty() { "" } else { " + đọc lại dòng viết tay" }
    ));
    Ok((Some(TrangLlm { text, focus, how, rot }), String::new()))
}

#[allow(clippy::too_many_arguments)]
fn trang_trong(ten_file: &str, so_trang: i64, anh: &Path, engine: &str, status: &str, error: &str, text: String, mean_conf: V) -> Trang {
    Trang {
        file: ten_file.to_string(),
        page: so_trang,
        image: anh.to_string_lossy().into_owned(),
        engine: engine.to_string(),
        status: status.to_string(),
        error: error.to_string(),
        text,
        mean_conf,
        words: Vec::new(),
        offsets: Vec::new(),
        alt: None,
        text_focus: String::new(),
    }
}

/// `extract.text_layer` qua trợ thủ Python (chỉ gọi khi pdfium thấy có chữ).
fn lop_chu(llm: &Llm, pdf: &Path) -> Result<Vec<String>, LoiHoSo> {
    let tro_thu = llm.goc_du_an.join("scripts").join("ocr").join("lop_chu.py");
    let ra = Command::new(&llm.python)
        .args(["-X", "utf8"])
        .arg(&tro_thu)
        .arg(pdf)
        .output()
        .map_err(|e| LoiHoSo("OSError".into(), format!("không chạy được trợ thủ lớp chữ ({e})")))?;
    if !ra.status.success() {
        return Err(LoiHoSo("RuntimeError".into(), "trợ thủ lớp chữ lỗi".into()));
    }
    let j = cau_hinh::json::doc_byte(&ra.stdout).map_err(|_| LoiHoSo("RuntimeError".into(), "trợ thủ lớp chữ trả lạ".into()))?;
    j.ds()
        .map(|d| d.iter().map(|x| x.chu().unwrap_or_default().to_string()).collect())
        .ok_or_else(|| LoiHoSo("RuntimeError".into(), "trợ thủ lớp chữ trả lạ".into()))
}

/// Ảnh trang ở thư mục tạm: `ten` = tên PNG bản Python ghi (vào JSON), `tep` = file thô thật.
struct AnhTam {
    ten: PathBuf,
    tep: PathBuf,
    w: u32,
    h: u32,
}

/// Tên số chữ: số ký tự (code point) như `len()` của Python
fn dai(s: &str) -> usize {
    s.chars().count()
}

/// `extract.read_pdf(pdf, tam, engine='llm', doc_lai_viet_tay, max_side)`. Trang lỗi LLM → status 'loi'. `max_side`: cạnh dài ảnh của
/// lượt đọc trang (None = `LLM_MAX_SIDE`). `so`: sổ đếm lời gọi model của hồ sơ.
pub fn read_pdf(
    llm: &Llm,
    pdf_path: &Path,
    tam: &Path,
    doc_lai_viet_tay: bool,
    max_side: Option<u32>,
    so: &Mutex<JTu>,
) -> Result<Vec<TrangDoc>, LoiHoSo> {
    let name = pdf_path.file_name().map(|x| x.to_string_lossy().into_owned()).unwrap_or_default();
    let stem = cau_hinh::tep::than(&name).to_string();
    let anh = pdf::dung_trang(pdf_path).map_err(|e| match e {
        pdf::Loi::Pdf(c) => LoiHoSo("PdfiumError".into(), c),
        pdf::Loi::Nhuong(c) => LoiHoSo("KhongChac".into(), c.into()),
    })?;
    let mut rendered = Vec::new();
    for (i, a) in anh.into_iter().enumerate() {
        let t = AnhTam {
            ten: tam.join(format!("{stem}_p{}.png", i + 1)),
            tep: tam.join(format!("{stem}_p{}.rgb", i + 1)),
            w: a.w,
            h: a.h,
        };
        std::fs::write(&t.tep, &a.rgb).map_err(|e| LoiHoSo("OSError".into(), format!("không ghi được ảnh trang ({e})")))?;
        rendered.push((i64::try_from(i + 1).unwrap_or(0), t));
    }
    let co_chu = pdf::co_chu(pdf_path).map_err(|_| LoiHoSo("PdfiumError".into(), "không đọc được chữ".into()))?;
    let layers = if co_chu { lop_chu(llm, pdf_path)? } else { Vec::new() };
    let layer = |n: i64| -> &str { usize::try_from(n - 1).ok().and_then(|i| layers.get(i)).map_or("", String::as_str) };
    let need: Vec<usize> = (0..rendered.len())
        .filter(|&i| rendered.get(i).is_some_and(|r| dai(layer(r.0)) < 40))
        .collect();
    // các trang của một file gửi cùng lúc (LLM_PAGE_WORKERS luồng), kết quả ghép đúng thứ tự trang
    let ket: Mutex<Vec<(usize, KqTrang)>> = Mutex::new(Vec::new());
    let hang: Mutex<std::vec::IntoIter<usize>> = Mutex::new(need.clone().into_iter());
    std::thread::scope(|s| {
        for _ in 0..LLM_PAGE_WORKERS.min(need.len().max(1)) {
            s.spawn(|| {
                while let Some(i) = hang.lock().ok().and_then(|mut h| h.next()) {
                    let Some((n, p)) = rendered.get(i) else { break };
                    let r = llm_page(llm, p, &name, *n, doc_lai_viet_tay, max_side, so);
                    if let Ok(mut k) = ket.lock() {
                        k.push((i, r));
                    }
                }
            });
        }
    });
    let mut ket = ket.into_inner().unwrap_or_default();
    ket.sort_by_key(|x| x.0);
    let mut theo: Vec<Option<(Option<TrangLlm>, String)>> = (0..rendered.len()).map(|_| None).collect();
    for (i, r) in ket {
        if let Some(o) = theo.get_mut(i) {
            *o = Some(r?);
        }
    }
    let mut pages = Vec::new();
    for (i, (n, a)) in rendered.iter().enumerate() {
        let p = &a.ten;
        let l = layer(*n);
        if dai(l) >= 40 {
            pages.push(TrangDoc {
                pr: trang_trong(&name, *n, p, "text-layer", "ok", "", l.to_string(), V::Thuc(100.0)),
                rotation: 0,
            });
            continue;
        }
        match theo.get_mut(i).and_then(Option::take) {
            Some((Some(t), _)) => {
                let mut pr = trang_trong(&name, *n, p, &t.how, "ok", "", t.text, V::Thuc(0.0));
                pr.text_focus = t.focus;
                pages.push(TrangDoc { pr, rotation: t.rot });
            }
            Some((None, why)) => pages.push(TrangDoc {
                pr: trang_trong(
                    &name,
                    *n,
                    p,
                    "none",
                    "loi",
                    &format!("LLM không đọc được: {why}"),
                    String::new(),
                    V::Thuc(0.0),
                ),
                rotation: 0,
            }),
            None => return Err(LoiHoSo("RuntimeError".into(), "thiếu kết quả trang".into())),
        }
    }
    Ok(pages)
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn goc_nhu_regex() {
        for (s, g) in [
            ("270", 270),
            ("90", 90),
            ("0", 0),
            ("xoay 180 độ", 180),
            ("1270", 0),
            ("90.", 90),
            ("", 0),
            ("2700 90", 90),
        ] {
            assert_eq!(goc_tra_loi(s), g, "{s}");
        }
    }
}
