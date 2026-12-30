//! OCR bằng LLM — bản Rust của `scripts/ocr/llm_ocr.py` (docs/ke-hoach-rust.md GĐ5): dựng yêu cầu (OpenAI `/chat/completions`, Gemini
//! `generateContent`), gửi ảnh, đọc trả lời (JSON, stream SSE), phân loại lỗi (khóa sai, tài khoản 9router mất đăng nhập, hết hạn mức,
//! 5xx…), thử lại (429/5xx ngủ 5 rồi 15 giây; mạng / hết giờ thử lại MỘT lần với ảnh nhỏ) và chuyển nhà cung cấp.
//!
//! Hàm công khai (chuỗi kết quả / lý do trùng từng ký tự bản Python):
//! - [`doc_trang`] = `transcribe`, [`thu_model`] = `thu_model`, [`kiem_ket_noi`] = `kiem_ket_noi`
//! - [`doc_trang_dem`] = `transcribe` kèm số đếm từng lời gọi ([`LoiGoi`] = `ghi_goi`: token của khối usage, tên mô hình, thời gian)
//! - [`co_khoa`] = `available_providers` (khóa: biến môi trường, thiếu thì `.secrets/khoa_api.env` — truyền `CauHinh::bien` của crate
//!   `cau_hinh`), [`nha_mac_dinh`] = `config.LLM_PROVIDERS`
//! - [`nguyen_nhan`], [`mo_ta_nguyen_nhan`], [`is_quota_error`], [`is_timeout_error`], [`thong_diep_loi`], [`gon`]
//! - [`anh::anh_gui`] = `_image_payload` (crate `image`), [`anh::NguonTep`]
//! - [`LLM_SEND_ALLOWED`] = `config.LLM_SEND_ALLOWED`, [`ly_do_chan`] = `ly_do_chan` — cổng loại ảnh (BM-10): nơi gửi ảnh ngoài cầu Python
//!   (`banin buoc-4`, `trang.rs`) kiểm trước [`doc_trang_dem`]; cầu Python (crate `py`) đã qua cổng của `transcribe` bản Python
//!
//! Chỉ HTTP thường (9router ở http://127.0.0.1): `https://` hay URL lạ → [`KhongChac`] trước khi gửi gì. Dạng phản hồi mà bản Python
//! ném lỗi không bắt (content không phải chuỗi…) hay bản Rust không chắc đọc trùng (bảng mã lạ, JSON có NaN…) → [`KhongChac`] — có thể
//! sau khi đã gửi: nơi gọi tự quyết (cầu Python gọi lại bản Python).

pub mod anh;
mod gui;
mod loi;
mod py;
mod tra_loi;

use std::fmt;

use serde_json::json;

pub use gui::{Gui, GuiHttp, LoiGui, PhuongThuc, YeuCau, url_gui_duoc};
pub use loi::{
    LOI_DUNG_SOM, LoiNhaCungCap, NGUYEN_NHAN, QUA_TAI, gon, is_quota_error, is_timeout_error, mo_ta_nguyen_nhan, nguyen_nhan,
    thong_diep_loi,
};
pub use tra_loi::{PhanHoi, doc_sse};

use loi::Hong;
use tra_loi::SoThan;

/// Dạng bản Rust không chắc làm trùng bản Python (lý do không mang dữ liệu).
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct KhongChac(pub &'static str);

impl fmt::Display for KhongChac {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(self.0)
    }
}

impl std::error::Error for KhongChac {}

pub const PROMPT: &str = concat!(
    "Bạn là công cụ chép lại văn bản (OCR) cho giấy tờ hành chính Việt Nam. Hãy chép CHÍNH XÁC toàn bộ chữ trên ảnh ",
    "theo thứ tự đọc tự nhiên (ảnh có thể bị xoay 90° hoặc 180°: đọc theo hướng của chữ). Mỗi dòng trên ảnh là một dòng kết quả; ",
    "với BẢNG, mỗi hàng của bảng là một dòng, các ô cách nhau bằng \" | \". Giữ nguyên dấu tiếng Việt, chữ hoa/thường, số, ngày tháng, ",
    "dấu câu và các nhãn in sẵn (ví dụ \"Số / No.:\", \"Thửa đất số:\", \"Tờ bản đồ:\", \"Số vào sổ cấp GCN:\", \"Việt Yên, ngày ... tháng ... năm ...\"); ",
    "KHÔNG dịch nhãn sang tiếng Anh, không thêm nhãn hay chữ không có trên ảnh. ",
    "Chữ viết tay (ngày tháng, số vào sổ, tên người, số thửa) phải chép đúng từng ký tự; TUYỆT ĐỐI không đoán, không bịa: ",
    "chỗ mờ hoặc không chắc ghi [không đọc được]. Nếu là thẻ căn cước: chép cả dòng MRZ ở mặt sau nguyên văn. ",
    "Không tóm tắt, không giải thích, không dùng markdown."
);
/// Câu hỏi hướng trang (ảnh nhỏ 600 px): model trả đúng một số
pub const PROMPT_GOC: &str = concat!(
    "Ảnh này là một trang giấy tờ. Chữ trên ảnh đang nằm theo hướng nào? Trả lời đúng MỘT số: 0 nếu chữ đọc được ",
    "bình thường, 90 nếu phải xoay ảnh 90 độ ngược chiều kim đồng hồ để đọc, 270 nếu phải xoay 90 độ theo chiều kim ",
    "đồng hồ, 180 nếu ảnh lộn ngược. Chỉ trả lời số."
);
/// Lượt đọc lại dòng viết tay trên GCN
pub const PROMPT_VIET_TAY: &str = concat!(
    "Ảnh là một trang Giấy chứng nhận quyền sử dụng đất. Chỉ chép lại đúng hai dòng sau nếu có trên ảnh, từng ký tự ",
    "kể cả phần viết tay, không đoán, không thêm gì khác: (1) dòng \"<địa danh>, ngày ... tháng ... năm ...\" (dòng ngày ký, ",
    "ngày/tháng/năm có thể viết tay); (2) dòng \"Số vào sổ cấp GCN: ...\" hoặc \"Vào sổ cấp giấy chứng nhận ... Số ...\". ",
    "Ký tự nào không chắc ghi [không đọc được]. Mỗi dòng một dòng kết quả, không có gì khác."
);
/// Yêu cầu thử của thu_model (không ảnh / dữ liệu cá nhân)
pub const PROMPT_THU: &str = "Trả lời đúng một chữ: OK";
/// `config.LLM_SEND_ALLOWED` (BM-10): loại ảnh được gửi model — khóa của `config.LLM_LOAI_ANH` ('gcn' GCN, 'gt' thẻ CCCD, 'don' hồ sơ
/// đơn ĐKĐĐ, 'phieu_ke_thua' Phiếu kê thửa); pytest so với config.py.
pub const LLM_SEND_ALLOWED: &[&str] = &["gcn", "gt", "don", "phieu_ke_thua"];

/// `llm_ocr.block_reason`: None khi `loai_anh` có trong [`LLM_SEND_ALLOWED`], không thì câu lý do (trùng bản Python) — nơi gọi không gửi gì,
/// coi như model không đọc được (None, lý do).
pub fn ly_do_chan(loai_anh: Option<&str>) -> Option<String> {
    match loai_anh {
        None | Some("") => Some("chặn gửi model: lời gọi không ghi loại ảnh (loai_anh=)".into()),
        Some(l) if !LLM_SEND_ALLOWED.contains(&l) => Some(format!("chặn gửi model: loại ảnh '{l}' không có trong config.LLM_SEND_ALLOWED")),
        Some(_) => None,
    }
}

/// Câu khi không nhà cung cấp nào có khóa
pub const KHONG_KHOA: &str = "Không có khóa API (đặt NINE_ROUTER_API_KEY bằng setx hoặc trong .secrets/khoa_api.env)";

/// Kiểu endpoint.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Loai {
    /// Tương thích OpenAI (/chat/completions) — 9router
    OpenAi,
    /// API Google generativelanguage trực tiếp
    Gemini,
}

/// Một mục của config.LLM_PROVIDERS.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct NhaCungCap {
    pub ten: String,
    pub loai: Loai,
    /// base_url
    pub goc: String,
    /// key_env: tên biến chứa khóa, theo thứ tự
    pub bien_khoa: Vec<String>,
    pub model: String,
}

/// config.LLM_PROVIDERS (chỉ 9router, quyết định 22/10/2026) — pytest so với config.py.
pub fn nha_mac_dinh() -> Vec<NhaCungCap> {
    vec![NhaCungCap {
        ten: "combo-9router".into(),
        loai: Loai::OpenAi,
        goc: "http://127.0.0.1:20128/v1".into(),
        bien_khoa: vec!["NINE_ROUTER_API_KEY".into()],
        model: "bat-lin".into(),
    }]
}

/// Nhà cung cấp kèm khóa. `khoa` None chỉ khi nơi gọi đưa danh sách chưa lọc (Python khi đó gửi "Bearer None").
#[derive(Clone)]
pub struct NhaCoKhoa {
    pub nha: NhaCungCap,
    pub khoa: Option<String>,
}

/// `available_providers`: các nhà cung cấp có khóa — `tim(tên biến)` trả giá trị (rỗng coi như không có).
pub fn co_khoa(ds: &[NhaCungCap], tim: impl Fn(&str) -> Option<String>) -> Vec<NhaCoKhoa> {
    ds.iter()
        .filter_map(|n| {
            let khoa = n.bien_khoa.iter().find_map(|b| tim(b).filter(|v| !v.is_empty()))?;
            Some(NhaCoKhoa {
                nha: n.clone(),
                khoa: Some(khoa),
            })
        })
        .collect()
}

/// Tham số của một lượt đọc.
#[derive(Clone, Debug)]
pub struct TuyChon {
    /// Câu lệnh thay PROMPT (rỗng / None → PROMPT)
    pub prompt: Option<String>,
    /// Cạnh dài ảnh gửi đi (None / 0 → LLM_MAX_SIDE của nguồn ảnh)
    pub max_side: Option<u32>,
    /// Giây chờ mỗi yêu cầu (config.LLM_TIMEOUT)
    pub cho: f64,
    /// Cạnh dài ảnh lần thử lại sau lỗi mạng (config.LLM_RETRY_MAX_SIDE)
    pub canh_thu_lai: u32,
    /// Giây ngủ trước mỗi lần thử lại 429/5xx (RETRY_WAIT)
    pub cho_thu_lai: Vec<f64>,
    /// `config.LLM_CACHE_PROMPT`: câu lệnh thành tin system đặt đầu yêu cầu ([`yeu_cau_doc`])
    pub he_thong: bool,
}

impl Default for TuyChon {
    fn default() -> Self {
        TuyChon {
            prompt: None,
            max_side: None,
            cho: 75.0,
            canh_thu_lai: 1400,
            cho_thu_lai: vec![5.0, 15.0],
            he_thong: false,
        }
    }
}

/// Ảnh base64 để gửi: `anh(max_side)` — lần đầu max_side của lượt đọc, lần thử lại sau lỗi mạng cạnh nhỏ hơn.
pub trait NguonAnh {
    type Loi;
    fn anh(&mut self, max_side: Option<u32>) -> Result<String, Self::Loi>;
}

/// Kết quả `transcribe`.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum KetQua {
    /// (text, 'tên:model')
    Doc { chu: String, nguon: String },
    /// (None, lý do) — `cac_ly_do` là danh sách `log.append` nhận (rỗng khi không có khóa: Python không ghi log)
    Khong { ly_do: String, cac_ly_do: Vec<String> },
}

/// Lượt đọc dừng giữa chừng.
#[derive(Debug)]
pub enum LoiDoc<E> {
    /// Nguồn ảnh hay hàm ngủ báo lỗi (bản Python ném tiếp)
    Ngoai(E),
    KhongChac(KhongChac),
}

impl<E> From<KhongChac> for LoiDoc<E> {
    fn from(k: KhongChac) -> Self {
        LoiDoc::KhongChac(k)
    }
}

fn goc_bo_gach(goc: &str) -> &str {
    goc.trim_end_matches('/')
}

fn them_khoa(url: String, khoa: Option<&str>) -> String {
    match khoa {
        None => url,
        Some(k) => {
            let noi = if url.contains('?') { '&' } else { '?' };
            format!(
                "{url}{noi}{}",
                form_urlencoded::Serializer::new(String::new()).append_pair("key", k).finish()
            )
        }
    }
}

fn bearer(khoa: Option<&str>) -> Option<String> {
    Some(format!("Bearer {}", khoa.unwrap_or("None")))
}

/// URL của mọi yêu cầu một lượt sẽ gửi, kiểm trước.
fn kiem_url(ds: &[NhaCoKhoa], duoi: impl Fn(&NhaCungCap) -> String) -> Result<(), KhongChac> {
    if ds
        .iter()
        .all(|n| url_gui_duoc(&format!("{}{}", goc_bo_gach(&n.nha.goc), duoi(&n.nha))))
    {
        Ok(())
    } else {
        Err(KhongChac("URL không phải http:// bản Rust gửi được"))
    }
}

fn duoi_goi(n: &NhaCungCap) -> String {
    match n.loai {
        Loai::OpenAi => "/chat/completions".into(),
        Loai::Gemini => format!("/models/{}:generateContent", n.model),
    }
}

/// Yêu cầu đọc một ảnh (`_call_openai` / `_call_gemini`, phần dựng). `he_thong` = `config.LLM_CACHE_PROMPT` (`_nho_dem`): câu
/// lệnh thành tin system đặt đầu (Gemini: `systemInstruction`), tin người dùng chỉ còn ảnh — để nhớ đệm được phần đầu yêu cầu.
pub fn yeu_cau_doc(n: &NhaCoKhoa, b64: &str, prompt: &str, cho: f64, he_thong: bool) -> YeuCau {
    let url = format!("{}{}", goc_bo_gach(&n.nha.goc), duoi_goi(&n.nha));
    match n.nha.loai {
        Loai::OpenAi => {
            let anh = json!({"type": "image_url", "image_url": {"url": format!("data:image/jpeg;base64,{b64}"), "detail": "high"}});
            let tin = if he_thong {
                json!([{"role": "system", "content": prompt}, {"role": "user", "content": [anh]}])
            } else {
                json!([{"role": "user", "content": [{"type": "text", "text": prompt}, anh]}])
            };
            YeuCau {
                phuong_thuc: PhuongThuc::Post,
                url,
                bearer: bearer(n.khoa.as_deref()),
                than: Some(json!({
                    "model": n.nha.model, "temperature": 0, "max_tokens": 4096, "stream": false, "messages": tin
                })),
                cho,
            }
        }
        Loai::Gemini => {
            let anh = json!({"inline_data": {"mime_type": "image/jpeg", "data": b64}});
            let cau_hinh = json!({"temperature": 0, "maxOutputTokens": 4096});
            let than = if he_thong {
                json!({"systemInstruction": {"parts": [{"text": prompt}]}, "contents": [{"parts": [anh]}], "generationConfig": cau_hinh})
            } else {
                json!({"contents": [{"parts": [{"text": prompt}, anh]}], "generationConfig": cau_hinh})
            };
            YeuCau {
                phuong_thuc: PhuongThuc::Post,
                url: them_khoa(url, n.khoa.as_deref()),
                bearer: None,
                than: Some(than),
                cho,
            }
        }
    }
}

/// Lỗi một lần gọi.
enum Hong1 {
    Ncc(LoiNhaCungCap),
    Mang(&'static str),
    KhongChac(KhongChac),
}

impl From<Hong> for Hong1 {
    fn from(h: Hong) -> Self {
        match h {
            Hong::Ncc(e) => Hong1::Ncc(e),
            Hong::KhongChac(k) => Hong1::KhongChac(k),
        }
    }
}

fn gui1(gui: &dyn Gui, yc: &YeuCau) -> Result<PhanHoi, Hong1> {
    gui.gui(yc).map_err(|e| match e {
        LoiGui::Mang(t) => Hong1::Mang(t),
        LoiGui::KhongChac(k) => Hong1::KhongChac(k),
    })
}

/// Số đếm của MỘT lời gọi model (một yêu cầu HTTP, kể cả lần thử lại / lần lỗi) — `ghi_goi` của bản Python: chỉ số đếm, không câu
/// lệnh, ảnh hay chữ trả lời.
#[derive(Clone, Debug, PartialEq)]
pub struct LoiGoi {
    /// Tên mô hình câu trả lời ghi (9router: mô hình thật phía sau combo); không có thì tên trong cấu hình
    pub model: String,
    /// Lời gọi không có câu trả lời dùng được (HTTP lỗi, mạng, phản hồi lạ / rỗng)
    pub loi: bool,
    /// Có câu trả lời mà không có khối usage ("không rõ", không đoán)
    pub khong_ro: bool,
    /// Số ảnh đã gửi
    pub anh: i64,
    /// (token vào, ra, tổng, phần vào đã nhớ đệm); None = không có số token
    pub token: Option<[i64; 4]>,
    /// Giây chờ lời gọi này
    pub giay: f64,
}

/// `CALLERS[kind](prov, b64, key, prompt)` → (chữ, số đếm của thân)
fn goi(n: &NhaCoKhoa, b64: &str, prompt: &str, tc: &TuyChon, gui: &dyn Gui) -> Result<(String, SoThan), Hong1> {
    let ph = gui1(gui, &yeu_cau_doc(n, b64, prompt, tc.cho, tc.he_thong))?;
    let ten = &n.nha.ten;
    loi::phan_loai(ten, &ph)?;
    Ok(match n.nha.loai {
        Loai::OpenAi => tra_loi::doc_openai(ten, &ph)?,
        Loai::Gemini => tra_loi::doc_gemini(ten, &ph)?,
    })
}

/// `transcribe`: thử lần lượt các nhà cung cấp (đã lọc có khóa). 429/5xx: ngủ `cho_thu_lai` rồi thử lại; tài khoản 9router mất đăng
/// nhập thì không; hết giờ / lỗi mạng: thử lại đúng MỘT lần với ảnh nhỏ (`canh_thu_lai`) rồi chuyển nhà cung cấp.
pub fn doc_trang<N: NguonAnh>(
    ds: &[NhaCoKhoa],
    nguon: &mut N,
    tc: &TuyChon,
    gui: &dyn Gui,
    ngu: &mut dyn FnMut(f64) -> Result<(), N::Loi>,
) -> Result<KetQua, LoiDoc<N::Loi>> {
    doc_trang_dem(ds, nguon, tc, gui, ngu, &mut |_| {})
}

/// [`doc_trang`] kèm số đếm: `ghi` nhận [`LoiGoi`] của từng yêu cầu đã gửi (đạt, phản hồi rỗng, lỗi nhà cung cấp, lỗi mạng) đúng lúc
/// bản Python gọi `ghi_goi`. Lượt dừng vì [`KhongChac`] không ghi yêu cầu cuối.
pub fn doc_trang_dem<N: NguonAnh>(
    ds: &[NhaCoKhoa],
    nguon: &mut N,
    tc: &TuyChon,
    gui: &dyn Gui,
    ngu: &mut dyn FnMut(f64) -> Result<(), N::Loi>,
    ghi: &mut dyn FnMut(LoiGoi),
) -> Result<KetQua, LoiDoc<N::Loi>> {
    if ds.is_empty() {
        return Ok(KetQua::Khong {
            ly_do: KHONG_KHOA.into(),
            cac_ly_do: Vec::new(),
        });
    }
    kiem_url(ds, duoi_goi)?;
    let prompt = tc.prompt.as_deref().filter(|p| !p.is_empty()).unwrap_or(PROMPT);
    let lon = nguon.anh(tc.max_side).map_err(LoiDoc::Ngoai)?;
    let mut nho: Option<String> = None;
    let mut ly_do = Vec::new();
    for n in ds {
        let ten = &n.nha.ten;
        let (mut dung_nho, mut lan, mut thu_mang) = (false, 0usize, false);
        loop {
            let cur = if dung_nho { nho.as_deref().unwrap_or(&lon) } else { &lon };
            let t0 = std::time::Instant::now();
            let kq = goi(n, cur, prompt, tc, gui);
            let mut dem = LoiGoi {
                model: n.nha.model.clone(),
                loi: true,
                khong_ro: false,
                anh: 1,
                token: None,
                giay: t0.elapsed().as_secs_f64(),
            };
            match &kq {
                Ok((chu, than)) => {
                    dem.loi = chu.is_empty();
                    dem.khong_ro = than.token.is_none();
                    dem.token = than.token;
                    if let Some(m) = &than.model {
                        dem.model.clone_from(m);
                    }
                    ghi(dem);
                }
                Err(Hong1::Ncc(_) | Hong1::Mang(_)) => ghi(dem),
                Err(Hong1::KhongChac(_)) => {}
            }
            let kq = kq.and_then(|(chu, _)| {
                if chu.is_empty() {
                    Err(Hong1::Ncc(LoiNhaCungCap {
                        ten: ten.clone(),
                        loai: "phan_hoi_rong",
                        chi_tiet: String::new(),
                    }))
                } else {
                    Ok(chu)
                }
            });
            match kq {
                Ok(chu) => {
                    return Ok(KetQua::Doc {
                        chu,
                        nguon: format!("{ten}:{}", n.nha.model),
                    });
                }
                Err(Hong1::Ncc(e)) => {
                    ly_do.push(e.to_string());
                    if matches!(e.loai, "het_han_muc" | "loi_may_chu") && lan < tc.cho_thu_lai.len() {
                        ngu(tc.cho_thu_lai[lan]).map_err(LoiDoc::Ngoai)?;
                        lan += 1;
                        continue;
                    }
                    break;
                }
                Err(Hong1::Mang(t)) => {
                    ly_do.push(format!(
                        "{ten}: mạng {t}{}",
                        if thu_mang { " (đã thử lại với ảnh nhỏ)" } else { "" }
                    ));
                    if !thu_mang {
                        thu_mang = true;
                        let canh = tc.canh_thu_lai.min(tc.max_side.filter(|v| *v != 0).unwrap_or(1_000_000));
                        if nho.is_none() {
                            nho = Some(nguon.anh(Some(canh)).map_err(LoiDoc::Ngoai)?);
                        }
                        dung_nho = true;
                        continue;
                    }
                    break;
                }
                Err(Hong1::KhongChac(k)) => return Err(LoiDoc::KhongChac(k)),
            }
        }
    }
    Ok(KetQua::Khong {
        ly_do: ly_do.join(" | "),
        cac_ly_do: ly_do,
    })
}

/// Kết quả `thu_model`.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum KetQuaThu {
    /// (True, '', tên nhà cung cấp trả lời được)
    Dat(String),
    /// (False, loại lỗi của nhà cung cấp đầu, lý do)
    Khong { loai: &'static str, ly_do: String },
}

/// `thu_model`: một yêu cầu thử RẤT NHỎ (chỉ PROMPT_THU, max_tokens 16, không ngủ thử lại), lần lượt các nhà cung cấp.
pub fn thu_model(ds: &[NhaCoKhoa], cho: f64, gui: &dyn Gui) -> Result<KetQuaThu, KhongChac> {
    if ds.is_empty() {
        return Ok(KetQuaThu::Khong {
            loai: "khong_khoa",
            ly_do: "chưa có khóa API".into(),
        });
    }
    kiem_url(ds, duoi_goi)?;
    let mut dau: Option<(&'static str, String)> = None;
    for n in ds {
        let url = format!("{}{}", goc_bo_gach(&n.nha.goc), duoi_goi(&n.nha));
        let yc = match n.nha.loai {
            Loai::Gemini => YeuCau {
                phuong_thuc: PhuongThuc::Post,
                url: them_khoa(url, n.khoa.as_deref()),
                bearer: None,
                than: Some(json!({"contents": [{"parts": [{"text": PROMPT_THU}]}], "generationConfig": {"maxOutputTokens": 16}})),
                cho,
            },
            Loai::OpenAi => YeuCau {
                phuong_thuc: PhuongThuc::Post,
                url,
                bearer: bearer(n.khoa.as_deref()),
                than: Some(json!({"model": n.nha.model, "max_tokens": 16, "stream": false,
                                  "messages": [{"role": "user", "content": PROMPT_THU}]})),
                cho,
            },
        };
        let kq = gui1(gui, &yc).and_then(|ph| loi::phan_loai(&n.nha.ten, &ph).map_err(Hong1::from));
        match kq {
            Ok(()) => return Ok(KetQuaThu::Dat(n.nha.ten.clone())),
            Err(Hong1::Ncc(e)) => {
                dau.get_or_insert_with(|| (e.loai, e.to_string()));
            }
            Err(Hong1::Mang(t)) => {
                dau.get_or_insert_with(|| ("mang", format!("{}: mạng {t}", n.nha.ten)));
            }
            Err(Hong1::KhongChac(k)) => return Err(k),
        }
    }
    let (loai, ly_do) = dau.unwrap_or(("mang", String::new()));
    Ok(KetQuaThu::Khong { loai, ly_do })
}

/// `kiem_ket_noi`: có khóa và endpoint trả lời GET <base_url>/models trong `cho` giây (không gửi ảnh) → (True, 'tên (model @
/// base_url)') hoặc (False, lý do). `cau_hinh`: config.LLM_PROVIDERS (câu "chưa có khóa …" kể tên biến của mọi mục).
pub fn kiem_ket_noi(ds: &[NhaCoKhoa], cau_hinh: &[NhaCungCap], cho: f64, gui: &dyn Gui) -> Result<(bool, String), KhongChac> {
    if ds.is_empty() {
        let mut bien: Vec<&str> = Vec::new();
        for b in cau_hinh.iter().flat_map(|n| n.bien_khoa.iter()) {
            if !bien.contains(&b.as_str()) {
                bien.push(b);
            }
        }
        return Ok((false, format!("chưa có khóa {}", bien.join(" / "))));
    }
    kiem_url(ds, |_| "/models".into())?;
    kiem_ket_noi_moi_url(ds, cau_hinh, cho, gui)
}

/// Như [`kiem_ket_noi`] nhưng không kiểm trước URL: `gui` tự gửi được mọi URL như requests (máy thợ `banin-tho`: https qua TLS của
/// Windows, theo chuyển hướng, chỉ lấy mã trả lời) — dùng khi [`kiem_ket_noi`] báo [`KhongChac`].
pub fn kiem_ket_noi_moi_url(ds: &[NhaCoKhoa], cau_hinh: &[NhaCungCap], cho: f64, gui: &dyn Gui) -> Result<(bool, String), KhongChac> {
    if ds.is_empty() {
        return kiem_ket_noi(ds, cau_hinh, cho, gui);
    }
    let mut ly_do = Vec::new();
    for n in ds {
        let url = format!("{}/models", goc_bo_gach(&n.nha.goc));
        let yc = match n.nha.loai {
            Loai::Gemini => YeuCau {
                phuong_thuc: PhuongThuc::Get,
                url: them_khoa(url, n.khoa.as_deref()),
                bearer: None,
                than: None,
                cho,
            },
            Loai::OpenAi => YeuCau {
                phuong_thuc: PhuongThuc::Get,
                url,
                bearer: bearer(n.khoa.as_deref()),
                than: None,
                cho,
            },
        };
        match gui.gui(&yc) {
            Err(LoiGui::Mang(_)) => ly_do.push(format!("không kết nối được {}", n.nha.goc)),
            Err(LoiGui::KhongChac(k)) => return Err(k),
            Ok(ph) if ph.ma == 200 => return Ok((true, format!("{} ({} @ {})", n.nha.ten, n.nha.model, n.nha.goc))),
            Ok(ph) => ly_do.push(format!(
                "{} trả HTTP {}{}",
                n.nha.goc,
                ph.ma,
                if ph.ma == 401 || ph.ma == 403 {
                    " — khóa sai hoặc không có quyền"
                } else {
                    ""
                }
            )),
        }
    }
    Ok((false, ly_do.join("; ")))
}

#[cfg(test)]
mod tests;
