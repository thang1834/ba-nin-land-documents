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

use super::khung::{MayKhung, khung_anh};
use super::{pdf, so_llm};

/// `config.LLM_PAGE_WORKERS`
pub const LLM_PAGE_WORKERS: usize = 4;
/// `config.LLM_TIMEOUT`
pub const LLM_TIMEOUT: f64 = 75.0;
/// `config.LLM_RETRY_MAX_SIDE`
pub const LLM_RETRY_MAX_SIDE: u32 = 1400;
/// `config.LLM_MAX_SIDE_GT` (0 = `LLM_MAX_SIDE` của crate llm_ocr): cạnh dài ảnh gửi model cho file GT
pub const LLM_MAX_SIDE_GT: u32 = 1400;
/// `config.LLM_MAX_SIDE_GCN` (0 = `LLM_MAX_SIDE` của crate llm_ocr): cạnh dài ảnh gửi model cho file GCN
pub const LLM_MAX_SIDE_GCN: u32 = 0;
/// `config.LLM_QR_THE`: trang GT có đúng một mã QR CCCD đọc được trên máy thì lấy thẻ từ mã, không gửi model
pub const LLM_QR_THE: bool = false;
/// `config.LLM_NHO_DEM_PROMPT` (PC-8 bước hai): câu lệnh thành tin system đặt đầu yêu cầu, tin người dùng chỉ còn ảnh
pub const LLM_NHO_DEM_PROMPT: bool = false;
/// `config.LLM_MODEL_NHO` (PC-8 bước hai; "" = tắt): model nhỏ hỏi hướng trang và đọc trang GT trước, không đạt thì model chính
pub const LLM_MODEL_NHO: &str = "";
/// `config.LLM_CAT_VUNG_VIET_TAY` (PC-8 bước hai): lượt đọc lại dòng viết tay chỉ gửi dải cắt quanh hai dòng (RapidOCR tìm)
pub const LLM_CAT_VUNG_VIET_TAY: bool = false;
/// `extract.VIET_TAY_LE`: dải cắt nới thêm trên / dưới dòng bằng chiều cao dòng
const VIET_TAY_LE: f64 = 1.0;
/// `extract.VIET_TAY_KHE`: px trắng giữa hai dải ghép
const VIET_TAY_KHE: u32 = 12;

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

#[allow(clippy::expect_used)] // mẫu viết sẵn, test chạy qua
static DONG_NGAY_KY: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"ng[a-z]?y[\s.:,]*\S{0,4}[\s.:,]*th[a-z]{0,3}ng[\s.:,]*\S{0,4}[\s.:,]*n[a-z]?m").expect("mẫu"));
#[allow(clippy::expect_used)] // mẫu viết sẵn, test chạy qua
static DONG_VAO_SO: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"vao\s*s").expect("mẫu"));

/// `extract._co_dong_viet_tay`
fn co_dong_viet_tay(text: &str) -> bool {
    let ft = fold(text);
    NGAY_KY.is_match(&ft) || ft.contains("vao so")
}

/// `ROT_ANSWER_RE.search(...)` → góc; không khớp → None
fn goc_tra_loi(s: &str) -> Option<i64> {
    let b = s.as_bytes();
    let mut i = 0;
    while i < b.len() {
        if b.get(i).is_some_and(u8::is_ascii_digit) && (i == 0 || !b.get(i - 1).is_some_and(u8::is_ascii_digit)) {
            // (0|90|180|270): thử theo thứ tự nhánh của re
            for (g, v) in [("0", 0), ("90", 90), ("180", 180), ("270", 270)] {
                if b.get(i..i + g.len()) == Some(g.as_bytes()) && !b.get(i + g.len()).is_some_and(u8::is_ascii_digit) {
                    return Some(v % 360);
                }
            }
        }
        i += 1;
    }
    None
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

/// Ảnh dải cắt đã dựng sẵn (lượt đọc lại viết tay khi `LLM_CAT_VUNG_VIET_TAY`): như PNG `<tên>_viet_tay.png` của bản Python.
struct NguonRgb(image::RgbImage);

impl NguonAnh for NguonRgb {
    type Loi = LoiAnh;

    fn anh(&mut self, max_side: Option<u32>) -> Result<String, LoiAnh> {
        anh_gui_rgb(self.0.clone(), 0, max_side)
    }
}

fn tuy_chon(prompt: Option<&str>, max_side: Option<u32>) -> TuyChon {
    TuyChon {
        prompt: prompt.map(str::to_string),
        max_side,
        cho: LLM_TIMEOUT,
        canh_thu_lai: LLM_RETRY_MAX_SIDE,
        he_thong: LLM_NHO_DEM_PROMPT,
        ..TuyChon::default()
    }
}

/// `llm_ocr.transcribe(path, rotation, prompt, max_side, model)` → (chữ | None, nguồn | lý do). `model`: tên model thay tên trong cấu
/// hình (`LLM_MODEL_NHO`). `so`: sổ đếm lời gọi model của hồ sơ (`so_llm` — mọi yêu cầu đã gửi, ở mọi luồng trang).
fn transcribe(
    llm: &Llm,
    anh: &AnhTam,
    xoay: i64,
    prompt: Option<&str>,
    max_side: Option<u32>,
    model: Option<&str>,
    so: &Mutex<JTu>,
) -> Result<(Option<String>, String), LoiHoSo> {
    let mut nguon = NguonTho {
        tep: &anh.tep,
        w: anh.w,
        h: anh.h,
        xoay: i32::try_from(xoay).unwrap_or(0),
    };
    goi_llm(llm, &mut nguon, prompt, max_side, model, so)
}

/// Phần gửi của [`transcribe`] với nguồn ảnh bất kỳ.
fn goi_llm<N: NguonAnh<Loi = LoiAnh>>(
    llm: &Llm,
    nguon: &mut N,
    prompt: Option<&str>,
    max_side: Option<u32>,
    model: Option<&str>,
    so: &Mutex<JTu>,
) -> Result<(Option<String>, String), LoiHoSo> {
    let doi;
    let ds = match model {
        Some(m) => {
            doi = llm
                .ds
                .iter()
                .map(|n| {
                    let mut n = n.clone();
                    n.nha.model = m.to_string();
                    n
                })
                .collect::<Vec<_>>();
            &doi
        }
        None => &llm.ds,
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
    match doc_trang_dem(ds, nguon, &tuy_chon(prompt, max_side), &GuiHttp, &mut ngu, &mut ghi) {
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

/// Cờ giảm chi phí của một file (PC-8 bước hai, hằng tắt sẵn).
#[derive(Clone, Copy)]
pub struct Giam<'a> {
    /// `read_pdf(…, doc_nho=True)` — file GT: có `LLM_MODEL_NHO` thì model nhỏ đọc trang trước
    pub doc_nho: bool,
    /// hai số cuối năm hiện tại (đọc thẻ của [`the_chac`])
    pub nam_nay: i64,
    /// máy đọc RapidOCR của lượt (dải cắt viết tay khi `LLM_CAT_VUNG_VIET_TAY`)
    pub may: Option<&'a MayKhung>,
}

/// `extract.the_chac`: văn bản trang GT do model nhỏ đọc đủ chắc để giữ — không có "[không đọc được]", có mặt thẻ, mặt nào cũng có số
/// 12 chữ số, mặt trước thêm họ tên và ngày sinh. Đọc thẻ bản Rust không chắc → coi như không đạt (model chính đọc lại).
fn the_chac(text: &str, file: &str, page: i64, nam_nay: i64) -> bool {
    if text.is_empty() || fold(text).contains("[khong doc duoc]") {
        return false;
    }
    let pr = trang_trong(file, page, Path::new(""), "", "ok", "", text.to_string(), V::Thuc(0.0));
    let Ok(cards) = loi::the::parse_gt_page(&pr, nam_nay) else {
        return false;
    };
    let co = |c: &V, k: &str| c.lay(k).and_then(|f| f.lay("value")).is_some_and(V::co);
    !cards.is_empty()
        && cards.iter().all(|c| {
            let so = c
                .lay("so_dinh_danh")
                .and_then(|f| f.lay("value"))
                .and_then(V::chu)
                .unwrap_or_default();
            so.len() == 12
                && so.bytes().all(|b| b.is_ascii_digit())
                && (c.lay("mat").and_then(V::chu) == Some("sau") || (co(c, "ho_ten") && co(c, "ngay_sinh")))
        })
}

/// `extract.dai_viet_tay`: các dải (y0, y1) 0–1 quanh dòng ngày ký / "vào sổ" trong khung RapidOCR (`DONG_NGAY_KY` / `DONG_VAO_SO`);
/// nhãn mà `text` có lại không có dòng nào trong khung → None.
fn dai_viet_tay(khung: &[ocr::DongKhung], text: &str) -> Option<Vec<(f64, f64)>> {
    let ft = fold(text);
    let mut dai: Vec<(f64, f64)> = Vec::new();
    let nhan: [(bool, &Regex); 2] = [(NGAY_KY.is_match(&ft), &DONG_NGAY_KY), (ft.contains("vao so"), &DONG_VAO_SO)];
    for (can, khop) in nhan {
        if !can {
            continue;
        }
        let hop: Vec<&ocr::DongKhung> = khung.iter().filter(|k| khop.is_match(&fold(&k.0))).collect();
        if hop.is_empty() {
            return None;
        }
        for k in hop {
            let h = k.4 - k.2;
            dai.push(((k.2 - VIET_TAY_LE * h).max(0.0), (k.4 + VIET_TAY_LE * h).min(1.0)));
        }
    }
    // dai.sort() của Python: theo y0 rồi y1
    dai.sort_by(|a, b| a.0.total_cmp(&b.0).then(a.1.total_cmp(&b.1)));
    let mut gop: Vec<(f64, f64)> = Vec::new();
    for (a, b) in dai {
        match gop.last_mut() {
            Some(g) if a <= g.1 => g.1 = g.1.max(b),
            _ => gop.push((a, b)),
        }
    }
    (!gop.is_empty()).then_some(gop)
}

/// `extract.anh_dai`: ghép các dải của ảnh trang (cả bề ngang, hàng sàn(y0 × cao) tới trần(y1 × cao)), cách VIET_TAY_KHE px trắng.
fn anh_dai(img: &image::RgbImage, dai: &[(f64, f64)]) -> image::RgbImage {
    let (w, h) = img.dimensions();
    let hh = f64::from(h);
    let phan: Vec<image::RgbImage> = dai
        .iter()
        .map(|&(a, b)| {
            let y0 = (a * hh) as u32;
            let y1 = (y0 + 1).max(h.min((b * hh).ceil() as u32));
            image::imageops::crop_imm(img, 0, y0, w, y1 - y0).to_image()
        })
        .collect();
    let cao = phan.iter().map(image::RgbImage::height).sum::<u32>() + VIET_TAY_KHE * (phan.len().saturating_sub(1) as u32);
    let mut out = image::RgbImage::from_pixel(w, cao, image::Rgb([255, 255, 255]));
    let mut y = 0i64;
    for p in &phan {
        image::imageops::replace(&mut out, p, 0, y);
        y += i64::from(p.height() + VIET_TAY_KHE);
    }
    out
}

/// `extract._vung_viet_tay`: ảnh dải cắt của lượt đọc lại viết tay — trang dựng thẳng, thu về tỉ lệ ảnh gửi model, RapidOCR tìm dòng;
/// không có máy đọc / không tìm thấy / lỗi → None (gửi cả trang).
fn vung_viet_tay(may: &MayKhung, anh: &AnhTam, xoay: i64, text: &str, max_side: Option<u32>) -> Option<image::RgbImage> {
    let b = std::fs::read(&anh.tep).ok()?;
    let img = image::RgbImage::from_raw(anh.w, anh.h, b)?;
    let img = match xoay.rem_euclid(360) {
        0 => img,
        90 => image::imageops::rotate270(&img),
        180 => image::imageops::rotate180(&img),
        270 => image::imageops::rotate90(&img),
        _ => return None,
    };
    let dai = dai_viet_tay(&khung_anh(may, &img)?, text)?;
    let gioi_han = max_side.filter(|v| *v != 0).unwrap_or(llm_ocr::anh::LLM_MAX_SIDE);
    let canh = img.width().max(img.height());
    let img = if canh > gioi_han {
        let r = f64::from(gioi_han) / f64::from(canh);
        let (w, h) = ((f64::from(img.width()) * r) as u32, (f64::from(img.height()) * r) as u32);
        image::imageops::resize(&img, w, h, image::imageops::FilterType::Lanczos3)
    } else {
        img
    };
    Some(anh_dai(&img, &dai))
}

/// `extract.llm_page` → (trang | None, lý do)
#[allow(clippy::too_many_arguments)]
fn llm_page(
    llm: &Llm,
    anh: &AnhTam,
    ten_file: &str,
    so_trang: i64,
    doc_lai_viet_tay: bool,
    max_side: Option<u32>,
    giam: Giam<'_>,
    so: &Mutex<JTu>,
) -> Result<(Option<TrangLlm>, String), LoiHoSo> {
    let t0 = Instant::now();
    // detect_rotation(ROTATE_DETECT='llm'): lỗi bất kỳ → 0; LLM_MODEL_NHO: model nhỏ hỏi trước, trả lời không có góc → model chính
    let rot = 'g: {
        if !LLM_MODEL_NHO.is_empty() {
            match transcribe(llm, anh, 0, Some(PROMPT_GOC), Some(600), Some(LLM_MODEL_NHO), so) {
                Ok((t, _)) => {
                    if let Some(g) = t.as_deref().and_then(|t| goc_tra_loi(t.trim())) {
                        break 'g g;
                    }
                }
                Err(_) => break 'g 0,
            }
        }
        match transcribe(llm, anh, 0, Some(PROMPT_GOC), Some(600), None, so) {
            Ok((Some(t), _)) => goc_tra_loi(t.trim()).unwrap_or(0),
            _ => 0,
        }
    };
    let mut doc = None;
    let mut roi = false;
    if giam.doc_nho && !LLM_MODEL_NHO.is_empty() {
        let (t, how) = transcribe(llm, anh, rot, None, max_side, Some(LLM_MODEL_NHO), so)?;
        match t {
            Some(t) if the_chac(&nfc(&t.replace('\r', "")), ten_file, so_trang, giam.nam_nay) => doc = Some((Some(t), how)),
            _ => roi = true,
        }
    }
    let (text, how) = match doc {
        Some(x) => x,
        None => transcribe(llm, anh, rot, None, max_side, None, so)?,
    };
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
    let mut cat = false;
    if doc_lai_viet_tay && co_dong_viet_tay(&text) {
        // LLM_CAT_VUNG_VIET_TAY: chỉ gửi dải cắt quanh hai dòng đó, không được thì cả trang
        let vung = match giam.may {
            Some(may) if LLM_CAT_VUNG_VIET_TAY => vung_viet_tay(may, anh, rot, &text, max_side),
            _ => None,
        };
        let (t2, _) = match vung {
            Some(v) => {
                cat = true;
                goi_llm(llm, &mut NguonRgb(v), Some(PROMPT_VIET_TAY), max_side, None, so)?
            }
            None => transcribe(llm, anh, rot, Some(PROMPT_VIET_TAY), max_side, None, so)?,
        };
        focus = nfc(&t2.unwrap_or_default().replace('\r', ""));
    }
    in_dong(&format!(
        "   · {ten_file} trang {so_trang}: {:.1}s {how}{}{}{}",
        t0.elapsed().as_secs_f64(),
        if roi {
            " (model nhỏ chưa chắc, model chính đọc lại)"
        } else {
            ""
        },
        if rot != 0 { format!(", xoay {rot}°") } else { String::new() },
        match (focus.is_empty(), cat) {
            (true, _) => "",
            (false, false) => " + đọc lại dòng viết tay",
            (false, true) => " + đọc lại dòng viết tay (dải cắt)",
        }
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

/// `extract.tach_qr_the` → `extract.van_ban_qr`: văn bản trang thẻ dựng từ chuỗi mã QR CCCD (None: không phải QR CCCD).
fn van_ban_qr(chuoi: &str) -> Option<(String, String)> {
    let p: Vec<&str> = chuoi.split('|').map(str::trim).collect();
    let so = *p.first()?;
    let ten = p.get(2).copied().unwrap_or_default();
    if !(so.chars().count() == 12 && so.chars().all(|c| c.is_ascii_digit())) || ten.is_empty() {
        return None;
    }
    let mut ns = p.get(3).copied().unwrap_or_default().to_string();
    if ns.chars().count() == 8 && ns.chars().all(|c| c.is_ascii_digit()) {
        ns = format!("{}/{}/{}", &ns[..2], &ns[2..4], &ns[4..]);
    }
    let ten = ten.split_whitespace().collect::<Vec<_>>().join(" ");
    Some((
        so.to_string(),
        format!(
            "CĂN CƯỚC CÔNG DÂN (đọc từ mã QR)
Số / No.: {so}
Họ và tên / Full name:
{}
Ngày sinh / Date of birth: {ns}
Giới tính / Sex: {}
Nơi thường trú / Place of residence: {}",
            ten.to_uppercase(),
            p.get(4).copied().unwrap_or_default(),
            p.get(5).copied().unwrap_or_default()
        ),
    ))
}

/// `extract.qr_the_trang`: ảnh trang (RGB thô) → văn bản thẻ từ mã QR khi trang có đúng một mã QR CCCD giải được (cùng số tính một),
/// mã 7 trường, và không có mã nào thấy mà không giải được; còn lại None (gửi model). Ảnh xám như `Image.convert('L')` của Pillow.
fn qr_the_trang(anh: &AnhTam) -> Option<String> {
    let b = std::fs::read(&anh.tep).ok()?;
    let d: Vec<u8> = b
        .as_chunks::<3>()
        .0
        .iter()
        .map(|p| ((u32::from(p[0]) * 19595 + u32::from(p[1]) * 38470 + u32::from(p[2]) * 7471 + 0x8000) >> 16) as u8)
        .collect();
    let xam = anh::Mat {
        w: anh.w as usize,
        h: anh.h as usize,
        c: 1,
        d,
    };
    let (ds, hong) = anh::qr::ma_trang(&xam);
    if hong > 0 {
        return None;
    }
    // (số, văn bản, số trường của mã)
    let mut theo: Vec<(String, String, usize)> = Vec::new();
    for c in &ds {
        let Some((so, t)) = van_ban_qr(c) else { continue };
        let n = c.split('|').count();
        match theo.iter_mut().find(|x| x.0 == so) {
            Some(x) => (x.1, x.2) = (t, n), // dict Python: cùng số thì mã sau ghi đè
            None => theo.push((so, t, n)),
        }
    }
    // chỉ mã 7 trường (thẻ gắn chip 2021, mã ở mặt trước cùng địa chỉ); mã 11 trường (căn cước 2024, mặt sau): model đọc
    match theo.as_slice() {
        [(_, t, 7)] => Some(t.clone()),
        _ => None,
    }
}

/// Tên số chữ: số ký tự (code point) như `len()` của Python
fn dai(s: &str) -> usize {
    s.chars().count()
}

/// `extract.read_pdf(pdf, tam, engine='llm', doc_lai_viet_tay, max_side, qr_the)`. Trang lỗi LLM → status 'loi'. `max_side`: cạnh dài ảnh
/// của lượt đọc trang (None = `LLM_MAX_SIDE`). `qr_the`: trang có mã QR CCCD đọc được (`qr_the_trang`) thành engine 'qr', không gửi
/// model. `giam`: cờ giảm chi phí ([`Giam`] — `doc_nho` của bản Python). `so`: sổ đếm lời gọi model của hồ sơ.
#[allow(clippy::too_many_arguments)]
pub fn read_pdf(
    llm: &Llm,
    pdf_path: &Path,
    tam: &Path,
    doc_lai_viet_tay: bool,
    max_side: Option<u32>,
    qr_the: bool,
    giam: Giam<'_>,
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
    let mut need: Vec<usize> = (0..rendered.len())
        .filter(|&i| rendered.get(i).is_some_and(|r| dai(layer(r.0)) < 40))
        .collect();
    // trang thẻ có mã QR CCCD đọc được trên máy: không gửi model
    let mut qr: Vec<Option<String>> = (0..rendered.len()).map(|_| None).collect();
    if qr_the {
        for &i in &need {
            let Some((n, a)) = rendered.get(i) else { continue };
            let t0 = Instant::now();
            if let Some(t) = qr_the_trang(a) {
                in_dong(&format!(
                    "   · {name} trang {n}: {:.1}s mã QR thẻ, không gửi model",
                    t0.elapsed().as_secs_f64()
                ));
                if let Some(o) = qr.get_mut(i) {
                    *o = Some(t);
                }
            }
        }
        need.retain(|&i| qr.get(i).is_some_and(Option::is_none));
    }
    // các trang của một file gửi cùng lúc (LLM_PAGE_WORKERS luồng), kết quả ghép đúng thứ tự trang
    let ket: Mutex<Vec<(usize, KqTrang)>> = Mutex::new(Vec::new());
    let hang: Mutex<std::vec::IntoIter<usize>> = Mutex::new(need.clone().into_iter());
    std::thread::scope(|s| {
        for _ in 0..LLM_PAGE_WORKERS.min(need.len().max(1)) {
            s.spawn(|| {
                while let Some(i) = hang.lock().ok().and_then(|mut h| h.next()) {
                    let Some((n, p)) = rendered.get(i) else { break };
                    let r = llm_page(llm, p, &name, *n, doc_lai_viet_tay, max_side, giam, so);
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
        if let Some(t) = qr.get_mut(i).and_then(Option::take) {
            pages.push(TrangDoc {
                pr: trang_trong(&name, *n, p, "qr", "ok", "", t, V::Thuc(0.0)),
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
            assert_eq!(goc_tra_loi(s).unwrap_or(0), g, "{s}");
        }
        assert_eq!(goc_tra_loi("0"), Some(0));
        assert_eq!(goc_tra_loi("1270"), None);
    }

    /// Cùng dữ liệu với `test_dai_viet_tay_va_anh_dai` (tests/test_ocr_modules.py): dải cắt, gộp dải chồng, cỡ ảnh ghép.
    #[test]
    fn dai_viet_tay_nhu_python() {
        let k = |t: &str, y0: f64, y1: f64| (t.to_string(), 0.1, y0, 0.9, y1, 0.9);
        let khung = vec![
            k("GIAY CHUNG NHAN", 0.0625, 0.125),
            k("Vit Yên, ngy 12 tháng 3 năm 2010", 0.5, 0.5625), // RapidOCR rụng dấu
            k("S vào s cp GCN: CH 01234", 0.75, 0.8125),
            k("vao so phu", 0.84375, 0.875),
        ];
        let text = "Việt Yên, ngày 12 tháng 3 năm 2010\nSố vào sổ cấp GCN: CH 01234";
        let dai = dai_viet_tay(&khung, text).unwrap_or_default();
        assert_eq!(dai, vec![(0.4375, 0.625), (0.6875, 0.90625)]);
        assert!(dai_viet_tay(&khung[..2], text).is_none());
        assert!(dai_viet_tay(&khung, "không có nhãn").is_none());
        let img = image::RgbImage::from_pixel(100, 1000, image::Rgb([0, 0, 0]));
        let ra = anh_dai(&img, &dai);
        assert_eq!(ra.dimensions(), (100, 188 + 220 + VIET_TAY_KHE));
        assert_eq!(ra.get_pixel(0, 188), &image::Rgb([255, 255, 255]));
        assert_eq!(ra.get_pixel(0, 187), &image::Rgb([0, 0, 0]));
        assert_eq!(ra.get_pixel(0, 200), &image::Rgb([0, 0, 0]));
    }

    /// Cùng văn bản với `test_the_chac` (tests/test_ocr_modules.py).
    #[test]
    fn the_chac_nhu_python() {
        let truoc = "CĂN CƯỚC CÔNG DÂN\nSố / No.: 024060009999\nHọ và tên / Full name:\nNGUYỄN VĂN THỬ\nNgày sinh / Date of birth: 01/02/1960\nGiới tính / Sex: Nam";
        assert!(the_chac(truoc, "GT.pdf", 1, 26));
        assert!(!the_chac(&truoc.replace("01/02/1960", "[không đọc được]"), "GT.pdf", 1, 26));
        assert!(!the_chac(&truoc.replace("024060009999", "024060009"), "GT.pdf", 1, 26));
        assert!(!the_chac("Trang trắng", "GT.pdf", 1, 26));
        assert!(!the_chac("", "GT.pdf", 1, 26));
    }

    /// Cùng chuỗi với `test_qr_the_khong_gui_model` (tests/test_ocr_modules.py): văn bản trùng `extract.van_ban_qr`.
    #[test]
    fn van_ban_qr_nhu_python() {
        let (so, t) =
            van_ban_qr("024060009999|123456789|Nguyễn Văn  Thử|01021960|Nam|Thôn Thử, Xã Thử, Bắc Ninh|15082021").unwrap_or_default();
        assert_eq!(so, "024060009999");
        assert_eq!(
            t,
            "CĂN CƯỚC CÔNG DÂN (đọc từ mã QR)\nSố / No.: 024060009999\nHọ và tên / Full name:\nNGUYỄN VĂN THỬ\nNgày sinh / Date of birth: \
             01/02/1960\nGiới tính / Sex: Nam\nNơi thường trú / Place of residence: Thôn Thử, Xã Thử, Bắc Ninh"
        );
        assert_eq!(
            van_ban_qr("024060009999|x|Tên|1960").map(|x| x.1.contains("Date of birth: 1960\n")),
            Some(true)
        );
        for s in [
            "https://vd.vn",
            "02406000999|x|Tên",
            "024060009999|x|",
            "０２４０６０００９９９９|x|Tên",
        ] {
            assert!(van_ban_qr(s).is_none(), "{s}");
        }
    }
}
